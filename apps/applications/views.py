import csv
import json
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView

from ai.services.candidate_insights_service import build_candidate_insights
from apps.accounts.mixins import CandidateRequiredMixin, RecruiterRequiredMixin
from apps.accounts.models import CandidateProfile
from apps.applications.forms import (
    ApplicationForm,
    ApplicationNoteForm,
    InterviewScheduleForm,
)
from apps.applications.models import (
    Application,
    ApplicationNote,
    BulkResumeItem,
    BulkUploadBatch,
    CandidateResume,
    Interview,
)
from apps.applications.validators import validate_resume_file
from apps.jobs.models import Job
from apps.notifications.models import Notification
from ml.pipeline.analyzer import analyze_resume
from ml.pipeline.batch_processor import launch_bulk_batch_async
from ml.pipeline.duplicate_detector import compute_sha256_file
from ml.pipeline.extractor import ResumeExtractionError


class ApplyToJobView(CandidateRequiredMixin, View):
    """Allow a candidate to apply to a published job with a PDF/DOCX resume."""

    def post(self, request, job_id):
        job = get_object_or_404(Job, pk=job_id, status=Job.Status.PUBLISHED)

        if Application.objects.filter(job=job, candidate=request.user).exists():
            messages.warning(request, "You have already applied to this position.")
            return redirect("jobs:detail", pk=job.pk)

        selected_resume_id = request.POST.get("candidate_resume_id", "").strip()
        selected_library_resume = None
        resume_file = None
        file_hash = ""
        snapshot_name = ""

        if selected_resume_id and selected_resume_id.isdigit():
            selected_library_resume = get_object_or_404(
                CandidateResume, pk=int(selected_resume_id), candidate=request.user
            )
            with selected_library_resume.file.open("rb") as fh:
                raw_bytes = fh.read()
            orig_filename = Path(selected_library_resume.file.name).name
            resume_file = ContentFile(raw_bytes, name=orig_filename)
            file_hash = selected_library_resume.file_hash or compute_sha256_file(selected_library_resume.file.path)
            snapshot_name = selected_library_resume.name
        else:
            form = ApplicationForm(request.POST, request.FILES)
            if not form.is_valid():
                for err in form.errors.get("resume", ["Invalid resume file."]):
                    messages.error(request, err)
                return redirect("jobs:detail", pk=job.pk)
            resume_file = form.cleaned_data["resume"]
            file_hash = compute_sha256_file(resume_file)
            snapshot_name = getattr(resume_file, "name", "resume")

        try:
            application = Application(
                job=job,
                candidate=request.user,
                candidate_resume=selected_library_resume,
                resume=resume_file,
                resume_snapshot_name=snapshot_name[:255],
                resume_hash=file_hash,
                status=Application.Status.APPLIED,
            )
            application.save()
        except IntegrityError:
            messages.warning(request, "You have already applied to this position.")
            return redirect("jobs:detail", pk=job.pk)

        try:
            analysis = analyze_resume(
                file_path=application.resume.path,
                job_description=job.description,
                required_skills=job.required_skills if isinstance(job.required_skills, list) else [],
                min_experience=job.min_experience,
                required_education=job.required_education,
            )
            application.ats_score = analysis["ats_score"]
            application.predicted_category = analysis["predicted_category"]
            application.category_confidence = analysis["category_confidence"]
            application.score_breakdown = analysis["score_breakdown"]
            application.matched_skills = analysis["matched_skills"]
            application.missing_skills = analysis["missing_skills"]
            application.extracted_entities = analysis["extracted_entities"]
            application.suggestions = analysis["suggestions"]
            application.save()
        except ResumeExtractionError as exc:
            application.delete()
            messages.error(request, f"Could not process resume: {exc}")
            return redirect("jobs:detail", pk=job.pk)

        ApplicationNote.objects.create(
            application=application,
            author=request.user,
            note="Application submitted and analyzed by ATS.",
            is_activity=True,
        )

        Notification.objects.create(
            recipient=job.recruiter,
            title=f"New Application: {job.title}",
            message=f"{request.user.full_name} applied with an ATS score of {application.ats_score:.1f}/100.",
            notification_type=Notification.NotificationType.APPLICATION_SUBMITTED,
            link=reverse("applications:detail", kwargs={"pk": application.pk}),
        )

        messages.success(
            request,
            f"Application submitted! Your explainable ATS match score is {application.ats_score:.1f}/100.",
        )
        return redirect("applications:detail", pk=application.pk)


class ApplicationListView(LoginRequiredMixin, ListView):
    """List applications for the current candidate or recruiter."""

    model = Application
    template_name = "applications/list.html"
    context_object_name = "applications"
    paginate_by = 15

    def get_queryset(self):
        user = self.request.user
        if user.is_recruiter:
            qs = Application.objects.filter(job__recruiter=user)
        else:
            qs = Application.objects.filter(candidate=user)

        qs = qs.select_related("job", "candidate")
        status = self.request.GET.get("status", "").strip()
        q = self.request.GET.get("q", "").strip()
        date_from = self.request.GET.get("date_from", "").strip()
        date_to = self.request.GET.get("date_to", "").strip()
        sort = self.request.GET.get("sort", "-applied_at").strip()

        if status:
            qs = qs.filter(status=status)
        if q:
            qs = qs.filter(
                Q(job__title__icontains=q)
                | Q(candidate__first_name__icontains=q)
                | Q(candidate__last_name__icontains=q)
                | Q(predicted_category__icontains=q)
            )
        if date_from:
            qs = qs.filter(applied_at__date__gte=date_from)
        if date_to:
            qs = qs.filter(applied_at__date__lte=date_to)

        allowed_sorts = {"-applied_at", "applied_at", "-ats_score", "ats_score"}
        return qs.order_by(sort if sort in allowed_sorts else "-applied_at")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["status_choices"] = Application.Status.choices
        return ctx


class ApplicationDetailView(LoginRequiredMixin, DetailView):
    """Detailed ATS score breakdown, extracted entities, suggestions, and notes."""

    model = Application
    template_name = "applications/detail.html"
    context_object_name = "application"

    def get_object(self, queryset=None):
        app = get_object_or_404(
            Application.objects.select_related("job", "job__recruiter", "candidate"),
            pk=self.kwargs["pk"],
        )
        user = self.request.user
        if user.is_recruiter and app.job.recruiter_id != user.id:
            raise PermissionDenied("You do not have access to this application.")
        if user.is_candidate and app.candidate_id != user.id:
            raise PermissionDenied("You do not have access to this application.")
        return app

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        ctx["status_choices"] = Application.Status.choices
        ctx["interviews"] = self.object.interviews.all()

        if user.is_recruiter:
            ctx["note_form"] = ApplicationNoteForm()
            ctx["notes"] = self.object.notes.select_related("author").all()
            ctx["interview_form"] = InterviewScheduleForm()
            ctx["insights"] = build_candidate_insights(self.object)
        else:
            # Strictly hide internal recruiter notes from candidates
            ctx["notes"] = (
                self.object.notes.filter(is_visible_to_candidate=True)
                .select_related("author")
                .all()
            )
        return ctx


class DownloadResumeView(LoginRequiredMixin, View):
    """Authorized resume file download (never exposed publicly)."""

    def get(self, request, pk):
        app = get_object_or_404(Application.objects.select_related("job"), pk=pk)
        user = request.user
        if user.is_recruiter and app.job.recruiter_id != user.id:
            raise PermissionDenied("Unauthorized resume access.")
        if user.is_candidate and app.candidate_id != user.id:
            raise PermissionDenied("Unauthorized resume access.")
        if not app.resume:
            raise Http404("Resume file not found.")
        try:
            file_handle = app.resume.open("rb")
        except FileNotFoundError as exc:
            raise Http404("Resume file missing from storage.") from exc
        filename = Path(app.resume.name).name
        return FileResponse(file_handle, as_attachment=True, filename=filename)


def _filter_recruiter_applications(request, base_qs):
    """ORM-backed advanced filtering & sorting for Candidate Ranking and CSV Export."""
    g = request.GET
    job_id = g.get("job", "").strip()
    q = g.get("q", "").strip()
    min_score = g.get("min_score", "").strip()
    max_score = g.get("max_score", "").strip()
    skill = g.get("skill", "").strip()
    skill_mode = g.get("skill_mode", "and").strip().lower()
    min_exp = g.get("min_exp", g.get("experience", "")).strip()
    max_exp = g.get("max_exp", "").strip()
    education_level = g.get("education_level", "").strip()
    degree = g.get("degree", "").strip()
    location = g.get("location", "").strip()
    category = g.get("category", "").strip()
    status = g.get("status", "").strip()
    date_from = g.get("date_from", "").strip()
    date_to = g.get("date_to", "").strip()
    certification = g.get("certification", "").strip()
    availability = g.get("availability", "").strip()
    interview_status = g.get("interview_status", "").strip()
    has_resume = g.get("has_resume", "").strip()
    min_completion = g.get("min_completion", "").strip()
    sort = g.get("sort", "-ats_score").strip()

    active_filters = []

    if job_id.isdigit():
        base_qs = base_qs.filter(job_id=int(job_id))
        active_filters.append(("job", f"Job #{job_id}"))
    if q:
        base_qs = base_qs.filter(
            Q(candidate__first_name__icontains=q)
            | Q(candidate__last_name__icontains=q)
            | Q(candidate__email__icontains=q)
            | Q(extracted_entities__icontains=q)
            | Q(job__title__icontains=q)
        )
        active_filters.append(("q", f"Search: {q}"))
    if min_score:
        try:
            base_qs = base_qs.filter(ats_score__gte=float(min_score))
            active_filters.append(("min_score", f"Score >= {min_score}"))
        except ValueError:
            pass
    if max_score:
        try:
            base_qs = base_qs.filter(ats_score__lte=float(max_score))
            active_filters.append(("max_score", f"Score <= {max_score}"))
        except ValueError:
            pass
    if skill:
        skill_terms = [s.strip() for s in skill.split(",") if s.strip()]
        if skill_terms:
            if skill_mode == "or":
                skill_q = Q()
                for term in skill_terms:
                    skill_q |= Q(matched_skills__icontains=term) | Q(extracted_entities__icontains=term)
                base_qs = base_qs.filter(skill_q)
            else:
                for term in skill_terms:
                    base_qs = base_qs.filter(
                        Q(matched_skills__icontains=term) | Q(extracted_entities__icontains=term)
                    )
            active_filters.append(("skill", f"Skills ({skill_mode.upper()}): {skill}"))
    if min_exp:
        try:
            val = float(min_exp)
            base_qs = base_qs.filter(
                Q(candidate__candidate_profile__experience_years__gte=val)
                | Q(extracted_entities__experience_years__gte=val)
            )
            active_filters.append(("min_exp", f"Exp >= {min_exp} yrs"))
        except ValueError:
            pass
    if max_exp:
        try:
            val = float(max_exp)
            base_qs = base_qs.filter(
                Q(candidate__candidate_profile__experience_years__lte=val)
                | Q(extracted_entities__experience_years__lte=val)
            )
            active_filters.append(("max_exp", f"Exp <= {max_exp} yrs"))
        except ValueError:
            pass
    if education_level:
        base_qs = base_qs.filter(
            Q(candidate__candidate_profile__highest_education__icontains=education_level)
            | Q(extracted_entities__icontains=education_level)
        )
        active_filters.append(("education_level", f"Education: {education_level}"))
    if degree:
        base_qs = base_qs.filter(
            Q(candidate__candidate_profile__degree__icontains=degree)
            | Q(extracted_entities__icontains=degree)
        )
        active_filters.append(("degree", f"Degree: {degree}"))
    if location:
        base_qs = base_qs.filter(
            Q(candidate__location__icontains=location) | Q(job__location__icontains=location)
        )
        active_filters.append(("location", f"Location: {location}"))
    if category:
        base_qs = base_qs.filter(predicted_category__icontains=category)
        active_filters.append(("category", f"Category: {category}"))
    if status:
        base_qs = base_qs.filter(status=status)
        active_filters.append(("status", f"Status: {status}"))
    if date_from:
        base_qs = base_qs.filter(applied_at__date__gte=date_from)
        active_filters.append(("date_from", f"From: {date_from}"))
    if date_to:
        base_qs = base_qs.filter(applied_at__date__lte=date_to)
        active_filters.append(("date_to", f"To: {date_to}"))
    if certification:
        base_qs = base_qs.filter(
            Q(candidate__candidate_profile__certifications__icontains=certification)
            | Q(extracted_entities__icontains=certification)
        )
        active_filters.append(("certification", f"Cert: {certification}"))
    if availability:
        base_qs = base_qs.filter(candidate__candidate_profile__availability=availability)
        active_filters.append(("availability", f"Availability: {availability}"))
    if interview_status:
        base_qs = base_qs.filter(interviews__status=interview_status).distinct()
        active_filters.append(("interview_status", f"Interview: {interview_status}"))
    if has_resume == "yes":
        base_qs = base_qs.exclude(resume="")
        active_filters.append(("has_resume", "Has Resume"))
    elif has_resume == "no":
        base_qs = base_qs.filter(Q(resume="") | Q(resume__isnull=True))
        active_filters.append(("has_resume", "No Resume"))
    if min_completion and min_completion.isdigit():
        base_qs = base_qs.filter(candidate__candidate_profile__completion_percentage__gte=int(min_completion))
        active_filters.append(("min_completion", f"Profile >= {min_completion}%"))

    sort_map = {
        "-ats_score": ("-ats_score", "-applied_at"),
        "ats_score": ("ats_score", "-applied_at"),
        "-applied_at": ("-applied_at", "-ats_score"),
        "applied_at": ("applied_at", "-ats_score"),
        "-experience": ("-candidate__candidate_profile__experience_years", "-ats_score"),
        "experience": ("candidate__candidate_profile__experience_years", "-ats_score"),
    }
    order_fields = sort_map.get(sort, ("-ats_score", "-applied_at"))
    return base_qs.order_by(*order_fields), active_filters


class CandidateRankingView(RecruiterRequiredMixin, TemplateView):
    """Smart Candidate Ranking & Advanced Filter workbench."""

    template_name = "applications/ranking.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        base_qs = (
            Application.objects.filter(job__recruiter=self.request.user)
            .select_related("job", "candidate", "candidate__candidate_profile")
            .prefetch_related("interviews")
        )
        filtered_qs, active_filters = _filter_recruiter_applications(self.request, base_qs)

        top_n = self.request.GET.get("top", "all").strip().lower()
        if top_n in ("10", "20", "50"):
            filtered_qs = filtered_qs[: int(top_n)]

        paginator = Paginator(filtered_qs, 25)
        page_obj = paginator.get_page(self.request.GET.get("page"))

        categories = (
            base_qs.exclude(predicted_category="")
            .values_list("predicted_category", flat=True)
            .distinct()
        )
        ctx.update(
            {
                "ranked_applications": page_obj.object_list,
                "page_obj": page_obj,
                "is_paginated": page_obj.has_other_pages(),
                "total_matched": paginator.count,
                "active_filters": active_filters,
                "recruiter_jobs": Job.objects.filter(recruiter=self.request.user),
                "categories": sorted(set(categories)),
                "status_choices": Application.Status.choices,
                "availability_choices": CandidateProfile.Availability.choices,
                "interview_status_choices": Interview.Status.choices,
            }
        )
        return ctx


class RecalculateMissingScoresView(RecruiterRequiredMixin, View):
    """Recalculate ATS scores only for applications with missing/zero scores."""

    def post(self, request):
        job_id = request.POST.get("job_id", "").strip()
        qs = Application.objects.filter(job__recruiter=request.user, ats_score=0.0).select_related("job")
        if job_id.isdigit():
            qs = qs.filter(job_id=int(job_id))

        updated = 0
        for app in qs:
            if not app.resume:
                continue
            try:
                analysis = analyze_resume(
                    file_path=app.resume.path,
                    job_description=app.job.description,
                    required_skills=app.job.required_skills if isinstance(app.job.required_skills, list) else [],
                    min_experience=app.job.min_experience,
                    required_education=app.job.required_education,
                )
                app.ats_score = analysis["ats_score"]
                app.predicted_category = analysis["predicted_category"]
                app.category_confidence = analysis["category_confidence"]
                app.score_breakdown = analysis["score_breakdown"]
                app.matched_skills = analysis["matched_skills"]
                app.missing_skills = analysis["missing_skills"]
                app.extracted_entities = analysis["extracted_entities"]
                app.suggestions = analysis["suggestions"]
                app.save()
                updated += 1
            except Exception:
                continue

        messages.success(request, f"Recalculated ATS scores for {updated} application(s).")
        return redirect("applications:ranking")


class CandidateComparisonView(RecruiterRequiredMixin, TemplateView):
    """Side-by-side comparison of 2 to 5 candidates for a job."""

    template_name = "applications/compare.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        recruiter_jobs = Job.objects.filter(recruiter=self.request.user)
        job_id = self.request.GET.get("job", "").strip()
        app_ids = [aid for aid in self.request.GET.getlist("apps") if aid.isdigit()][:5]

        selected_job = None
        job_applications = []
        compared_apps = []

        if job_id.isdigit():
            selected_job = get_object_or_404(Job, pk=int(job_id), recruiter=self.request.user)
            job_applications = list(
                Application.objects.filter(job=selected_job)
                .select_related("candidate")
                .order_by("-ats_score")
            )
            if len(app_ids) >= 2:
                compared_apps = list(
                    Application.objects.filter(job=selected_job, id__in=[int(i) for i in app_ids])
                    .select_related("candidate")
                    .order_by("-ats_score")
                )

        max_ats = max((a.ats_score for a in compared_apps), default=0)
        ctx.update(
            {
                "recruiter_jobs": recruiter_jobs,
                "selected_job": selected_job,
                "job_applications": job_applications,
                "compared_apps": compared_apps,
                "selected_app_ids": set(int(i) for i in app_ids),
                "max_ats": max_ats,
                "is_print": self.request.GET.get("export") == "print",
            }
        )
        return ctx


class ExportRankingCSVView(RecruiterRequiredMixin, View):
    """Export filtered candidate ranking to CSV."""

    def get(self, request):
        base_qs = Application.objects.filter(job__recruiter=request.user).select_related(
            "job", "candidate", "candidate__candidate_profile"
        )
        ranked_apps, _ = _filter_recruiter_applications(request, base_qs)

        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="candidate_ranking.csv"'

        writer = csv.writer(response)
        writer.writerow(
            [
                "Rank",
                "Candidate Name",
                "Email",
                "Job Title",
                "ATS Score",
                "Predicted Category",
                "Category Confidence",
                "Experience (Years)",
                "Matched Skills",
                "Missing Skills",
                "Status",
                "Applied At",
            ]
        )

        for idx, app in enumerate(ranked_apps, start=1):
            entities = app.extracted_entities or {}
            email = entities.get("email") or app.candidate.email
            exp_years = entities.get("experience_years")
            writer.writerow(
                [
                    idx,
                    app.candidate_display_name,
                    email,
                    app.job.title,
                    f"{app.ats_score:.1f}",
                    app.predicted_category,
                    f"{app.category_confidence:.2f}",
                    exp_years if exp_years is not None else "Unknown",
                    ", ".join(app.matched_skills or []),
                    ", ".join(app.missing_skills or []),
                    app.get_status_display(),
                    app.applied_at.strftime("%Y-%m-%d %H:%M"),
                ]
            )
        return response


class PipelineBoardView(RecruiterRequiredMixin, TemplateView):
    """Kanban-style hiring pipeline board for recruiters."""

    template_name = "applications/pipeline.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        job_id = self.request.GET.get("job", "").strip()
        qs = Application.objects.filter(job__recruiter=self.request.user).select_related(
            "job", "candidate"
        )
        if job_id.isdigit():
            qs = qs.filter(job_id=int(job_id))

        columns = []
        for value, label in Application.Status.choices:
            columns.append(
                {
                    "key": value,
                    "label": label,
                    "items": [a for a in qs if a.status == value],
                }
            )
        ctx["columns"] = columns
        ctx["recruiter_jobs"] = Job.objects.filter(recruiter=self.request.user)
        ctx["selected_job_id"] = job_id
        return ctx


class UpdateApplicationStatusView(RecruiterRequiredMixin, View):
    """CSRF-protected endpoint for updating application status via Kanban drag-and-drop or forms."""

    def post(self, request, pk):
        app = get_object_or_404(Application.objects.select_related("job", "candidate"), pk=pk)
        if app.job.recruiter_id != request.user.id:
            raise PermissionDenied("You do not own this job.")

        new_status = request.POST.get("status")
        if not new_status and request.content_type == "application/json":
            try:
                payload = json.loads(request.body.decode("utf-8"))
                new_status = payload.get("status")
            except (json.JSONDecodeError, UnicodeDecodeError):
                return JsonResponse({"error": "Invalid JSON payload."}, status=400)

        valid_statuses = dict(Application.Status.choices)
        if new_status not in valid_statuses:
            if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.content_type == "application/json":
                return JsonResponse({"error": "Invalid application status."}, status=400)
            messages.error(request, "Invalid status selected.")
            return redirect("applications:detail", pk=app.pk)

        old_label = app.get_status_display()
        if app.status != new_status:
            app.status = new_status
            app.save(update_fields=["status", "updated_at"])

            ApplicationNote.objects.create(
                application=app,
                author=request.user,
                note=f"Stage moved from {old_label} to {app.get_status_display()}.",
                is_activity=True,
            )

            notif_type = (
                Notification.NotificationType.INTERVIEW_SCHEDULED
                if new_status == Application.Status.INTERVIEW
                else Notification.NotificationType.STATUS_CHANGED
            )
            Notification.objects.create(
                recipient=app.candidate,
                title=f"Application Update: {app.job.title}",
                message=f"Your application status is now '{app.get_status_display()}'.",
                notification_type=notif_type,
                link=reverse("applications:detail", kwargs={"pk": app.pk}),
            )

        if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.content_type == "application/json":
            return JsonResponse(
                {
                    "status": "ok",
                    "application_id": app.id,
                    "new_status": app.status,
                    "new_status_display": app.get_status_display(),
                }
            )

        messages.success(request, f"Candidate moved to {app.get_status_display()}.")
        next_url = request.POST.get("next")
        return redirect(next_url or reverse("applications:detail", kwargs={"pk": app.pk}))


class AddApplicationNoteView(RecruiterRequiredMixin, View):
    """Add an internal recruiter note to an application."""

    def post(self, request, pk):
        app = get_object_or_404(Application.objects.select_related("job"), pk=pk)
        if app.job.recruiter_id != request.user.id:
            raise PermissionDenied("Unauthorized.")
        form = ApplicationNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.application = app
            note.author = request.user
            note.is_activity = False
            note.save()
            messages.success(request, "Note added.")
        else:
            messages.error(request, "Note cannot be empty.")
        return redirect("applications:detail", pk=app.pk)


class BulkUploadView(RecruiterRequiredMixin, TemplateView):
    """HR Bulk Resume Upload module (up to 100 PDF/DOCX resumes per batch)."""

    template_name = "applications/bulk_upload.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["recruiter_jobs"] = Job.objects.filter(recruiter=self.request.user)
        ctx["recent_batches"] = BulkUploadBatch.objects.filter(
            recruiter=self.request.user
        ).select_related("job")[:10]
        ctx["max_files"] = settings.MAX_BULK_UPLOAD_FILES
        ctx["max_size_mb"] = settings.MAX_UPLOAD_SIZE_MB
        return ctx

    def post(self, request):
        job_id = request.POST.get("job_id")
        job = get_object_or_404(Job, pk=job_id, recruiter=request.user)
        files = request.FILES.getlist("resumes")

        if not files:
            return JsonResponse({"error": "Please select at least one resume file."}, status=400)

        if len(files) > settings.MAX_BULK_UPLOAD_FILES:
            return JsonResponse(
                {"error": f"Maximum {settings.MAX_BULK_UPLOAD_FILES} resumes allowed per batch."},
                status=400,
            )

        batch = BulkUploadBatch.objects.create(
            recruiter=request.user,
            job=job,
            total_files=len(files),
            status=BulkUploadBatch.Status.PENDING,
        )

        seen_hashes = set()
        failed_count = 0
        duplicate_count = 0

        for f in files:
            try:
                validate_resume_file(f)
                file_hash = compute_sha256_file(f)
                if file_hash in seen_hashes:
                    BulkResumeItem.objects.create(
                        batch=batch,
                        original_filename=f.name[:255],
                        file_size=f.size,
                        file_hash=file_hash,
                        processing_status=BulkResumeItem.ProcessingStatus.DUPLICATE,
                        error_message="Duplicate file within the same upload batch.",
                        processed_at=timezone.now(),
                    )
                    duplicate_count += 1
                else:
                    seen_hashes.add(file_hash)
                    BulkResumeItem.objects.create(
                        batch=batch,
                        file=f,
                        original_filename=f.name[:255],
                        file_size=f.size,
                        file_hash=file_hash,
                        processing_status=BulkResumeItem.ProcessingStatus.PENDING,
                    )
            except ValidationError as exc:
                BulkResumeItem.objects.create(
                    batch=batch,
                    original_filename=f.name[:255],
                    file_size=getattr(f, "size", 0),
                    processing_status=BulkResumeItem.ProcessingStatus.FAILED,
                    error_message="; ".join(exc.messages),
                    processed_at=timezone.now(),
                )
                failed_count += 1

        batch.failed_files = failed_count
        batch.duplicate_files = duplicate_count
        batch.save(update_fields=["failed_files", "duplicate_files"])

        if batch.items.filter(processing_status=BulkResumeItem.ProcessingStatus.PENDING).exists():
            launch_bulk_batch_async(batch.id)
        else:
            batch.status = (
                BulkUploadBatch.Status.FAILED
                if failed_count > 0
                else BulkUploadBatch.Status.PARTIAL
            )
            batch.completed_at = timezone.now()
            batch.save(update_fields=["status", "completed_at"])

        return JsonResponse(
            {
                "batch_id": batch.id,
                "redirect_url": reverse("applications:bulk_detail", kwargs={"pk": batch.id}),
                "status_url": reverse("applications:bulk_status_api", kwargs={"pk": batch.id}),
            }
        )


class BulkBatchDetailView(RecruiterRequiredMixin, DetailView):
    """Display live progress and item results for a BulkUploadBatch."""

    model = BulkUploadBatch
    template_name = "applications/bulk_detail.html"
    context_object_name = "batch"

    def get_queryset(self):
        return BulkUploadBatch.objects.filter(recruiter=self.request.user).select_related("job")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["items"] = self.object.items.select_related("application").all()
        return ctx


class BulkBatchStatusAPIView(RecruiterRequiredMixin, View):
    """JSON polling endpoint for live bulk upload progress."""

    def get(self, request, pk):
        batch = get_object_or_404(BulkUploadBatch, pk=pk, recruiter=request.user)
        items_data = [
            {
                "id": item.id,
                "filename": item.original_filename,
                "status": item.processing_status,
                "status_display": item.get_processing_status_display(),
                "error_message": item.error_message,
                "application_id": item.application_id,
                "ats_score": item.application.ats_score if item.application else None,
            }
            for item in batch.items.select_related("application").all()
        ]
        return JsonResponse(
            {
                "batch_id": batch.id,
                "status": batch.status,
                "status_display": batch.get_status_display(),
                "total_files": batch.total_files,
                "successful_files": batch.successful_files,
                "failed_files": batch.failed_files,
                "duplicate_files": batch.duplicate_files,
                "remaining_files": batch.remaining_files,
                "processed_count": batch.processed_count,
                "items": items_data,
            }
        )
