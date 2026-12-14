from pathlib import Path

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import ListView, TemplateView

from ai.services.resume_improvement_service import (
    analyze_and_suggest_improvements,
    build_improved_docx_bytes,
)
from apps.accounts.mixins import CandidateRequiredMixin
from apps.applications.forms import CandidateResumeUploadForm
from apps.applications.models import Application, ApplicationNote, CandidateResume
from apps.jobs.models import Job
from apps.notifications.models import Notification
from ml.pipeline.duplicate_detector import compute_sha256_file
from ml.pipeline.entities import extract_entities
from ml.pipeline.extractor import ResumeExtractionError, extract_resume_text
from ml.pipeline.preprocessor import clean_text


class ApplicationTrackerView(CandidateRequiredMixin, ListView):
    """Visual application tracker with step-by-step timeline and shared feedback."""

    model = Application
    template_name = "applications/tracker.html"
    context_object_name = "applications"
    paginate_by = 10

    def get_queryset(self):
        return (
            Application.objects.filter(candidate=self.request.user)
            .select_related("job", "job__recruiter")
            .prefetch_related("interviews", "notes")
            .order_by("-updated_at")
        )


class WithdrawApplicationView(CandidateRequiredMixin, View):
    """Allow candidates to withdraw an active (non-final) application."""

    def post(self, request, pk):
        app = get_object_or_404(Application, pk=pk, candidate=request.user)
        if app.status in (Application.Status.HIRED, Application.Status.REJECTED, Application.Status.WITHDRAWN):
            messages.warning(request, "This application can no longer be withdrawn.")
            return redirect("applications:tracker")

        app.status = Application.Status.WITHDRAWN
        app.save(update_fields=["status", "updated_at"])

        ApplicationNote.objects.create(
            application=app,
            author=request.user,
            note="Application withdrawn by candidate.",
            is_activity=True,
            is_visible_to_candidate=True,
        )
        Notification.objects.create(
            recipient=app.job.recruiter,
            title=f"Application Withdrawn: {app.job.title}",
            message=f"{request.user.full_name} withdrew their application.",
            notification_type=Notification.NotificationType.STATUS_CHANGED,
            link=reverse("applications:detail", kwargs={"pk": app.pk}),
        )
        messages.info(request, f"Application for '{app.job.title}' withdrawn.")
        return redirect("applications:tracker")


class ResumeLibraryView(CandidateRequiredMixin, View):
    """Dedicated candidate resume management page."""

    template_name = "applications/resumes.html"

    def get(self, request):
        resumes = CandidateResume.objects.filter(candidate=request.user).prefetch_related("applications")
        return render(
            request,
            self.template_name,
            {
                "resumes": resumes,
                "upload_form": CandidateResumeUploadForm(),
            },
        )

    def post(self, request):
        form = CandidateResumeUploadForm(request.POST, request.FILES)
        if form.is_valid():
            resume_obj = form.save(commit=False)
            resume_obj.candidate = request.user
            uploaded = form.cleaned_data["file"]
            resume_obj.file_size = uploaded.size
            resume_obj.file_type = Path(uploaded.name).suffix.lstrip(".").upper()
            resume_obj.file_hash = compute_sha256_file(uploaded)

            if resume_obj.is_default or not CandidateResume.objects.filter(candidate=request.user).exists():
                CandidateResume.objects.filter(candidate=request.user).update(is_default=False)
                resume_obj.is_default = True

            resume_obj.save()
            try:
                raw_text = extract_resume_text(resume_obj.file.path)
                cleaned = clean_text(raw_text)
                resume_obj.extracted_text = cleaned
                resume_obj.extracted_entities = extract_entities(cleaned)
                resume_obj.save(update_fields=["extracted_text", "extracted_entities"])
            except ResumeExtractionError as exc:
                resume_obj.delete()
                messages.error(request, f"Resume rejected: {exc}")
                return redirect("applications:resumes")

            messages.success(request, f"Resume '{resume_obj.name}' uploaded and parsed.")
            return redirect("applications:resumes")

        resumes = CandidateResume.objects.filter(candidate=request.user).prefetch_related("applications")
        return render(
            request,
            self.template_name,
            {"resumes": resumes, "upload_form": form},
        )


class RenameCandidateResumeView(CandidateRequiredMixin, View):
    def post(self, request, pk):
        resume_obj = get_object_or_404(CandidateResume, pk=pk, candidate=request.user)
        new_name = request.POST.get("name", "").strip()
        if new_name:
            resume_obj.name = new_name[:200]
            resume_obj.save(update_fields=["name", "updated_at"])
            messages.success(request, "Resume renamed.")
        return redirect("applications:resumes")


class SetDefaultCandidateResumeView(CandidateRequiredMixin, View):
    def post(self, request, pk):
        resume_obj = get_object_or_404(CandidateResume, pk=pk, candidate=request.user)
        CandidateResume.objects.filter(candidate=request.user).update(is_default=False)
        resume_obj.is_default = True
        resume_obj.save(update_fields=["is_default", "updated_at"])
        messages.success(request, f"'{resume_obj.name}' set as your default resume.")
        return redirect("applications:resumes")


class DeleteCandidateResumeView(CandidateRequiredMixin, View):
    def post(self, request, pk):
        resume_obj = get_object_or_404(CandidateResume, pk=pk, candidate=request.user)
        name = resume_obj.name
        # Historical Application records keep their own copied FileField + resume_snapshot_name intact
        resume_obj.delete()
        messages.info(request, f"Deleted '{name}' from your resume library.")
        return redirect("applications:resumes")


class DownloadCandidateResumeView(CandidateRequiredMixin, View):
    def get(self, request, pk):
        resume_obj = get_object_or_404(CandidateResume, pk=pk)
        if resume_obj.candidate_id != request.user.id:
            raise PermissionDenied("Unauthorized.")
        if not resume_obj.file:
            raise Http404("File missing.")
        return FileResponse(
            resume_obj.file.open("rb"),
            as_attachment=True,
            filename=Path(resume_obj.file.name).name,
        )


class ResumeImprovementAssistantView(CandidateRequiredMixin, View):
    """AI Resume Improvement Assistant grounded in candidate's original resume."""

    template_name = "applications/resume_assistant.html"

    def get(self, request):
        resumes = CandidateResume.objects.filter(candidate=request.user)
        jobs = Job.objects.filter(status=Job.Status.PUBLISHED).order_by("-created_at")[:50]
        selected_resume_id = request.GET.get("resume")
        selected_job_id = request.GET.get("job")

        analysis = None
        selected_resume = None
        selected_job = None
        if selected_resume_id and selected_resume_id.isdigit():
            selected_resume = get_object_or_404(CandidateResume, pk=int(selected_resume_id), candidate=request.user)
            if selected_job_id and selected_job_id.isdigit():
                selected_job = get_object_or_404(Job, pk=int(selected_job_id), status=Job.Status.PUBLISHED)
            analysis = analyze_and_suggest_improvements(selected_resume, selected_job)

        return render(
            request,
            self.template_name,
            {
                "resumes": resumes,
                "jobs": jobs,
                "selected_resume": selected_resume,
                "selected_job": selected_job,
                "analysis": analysis,
            },
        )

    def post(self, request):
        """Download edited/improved resume as DOCX without modifying original file."""
        title = request.POST.get("title", "Improved Resume").strip() or "Improved Resume"
        content = request.POST.get("edited_content", "").strip()
        if not content:
            messages.error(request, "Resume content cannot be empty.")
            return redirect("applications:resume_assistant")

        docx_bytes = build_improved_docx_bytes(title, content)
        response = HttpResponse(
            docx_bytes,
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        safe_name = "".join(c if c.isalnum() or c in "-_ " else "_" for c in title).strip() or "improved_resume"
        response["Content-Disposition"] = f'attachment; filename="{safe_name}_improved.docx"'
        return response
