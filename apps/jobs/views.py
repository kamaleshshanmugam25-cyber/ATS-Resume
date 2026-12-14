from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, ListView, TemplateView, UpdateView

from ai.services.recommendation_service import get_job_recommendations
from apps.accounts.mixins import CandidateRequiredMixin, RecruiterRequiredMixin
from apps.accounts.models import get_or_create_candidate_profile
from apps.applications.models import Application, CandidateResume
from apps.jobs.forms import JobForm
from apps.jobs.models import HiddenRecommendation, Job, SavedJob
from ml.pipeline.entities import normalize_skill_list


class JobListView(LoginRequiredMixin, ListView):
    """
    Recruiters see their own jobs (draft/published/closed).
    Candidates see all published jobs with search & filters.
    """
    model = Job
    template_name = "jobs/list.html"
    context_object_name = "jobs"
    paginate_by = 12

    def get_queryset(self):
        user = self.request.user
        if user.is_recruiter:
            qs = Job.objects.filter(recruiter=user)
        else:
            qs = Job.objects.filter(status=Job.Status.PUBLISHED)

        qs = qs.annotate(
            applicant_count=Count("applications"),
            avg_score=Avg("applications__ats_score"),
        )

        q = self.request.GET.get("q", "").strip()
        location = self.request.GET.get("location", "").strip()
        exp = self.request.GET.get("experience", "").strip()
        emp_type = self.request.GET.get("employment_type", "").strip()
        status = self.request.GET.get("status", "").strip()

        if q:
            qs = qs.filter(
                Q(title__icontains=q)
                | Q(description__icontains=q)
                | Q(required_skills__icontains=q)
            )
        if location:
            qs = qs.filter(location__icontains=location)
        if exp.isdigit():
            qs = qs.filter(min_experience__lte=int(exp))
        if emp_type:
            qs = qs.filter(employment_type=emp_type)
        if status and user.is_recruiter:
            qs = qs.filter(status=status)

        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["employment_types"] = Job.EmploymentType.choices
        ctx["status_choices"] = Job.Status.choices
        if self.request.user.is_candidate:
            ctx["applied_job_ids"] = set(
                Application.objects.filter(candidate=self.request.user).values_list("job_id", flat=True)
            )
            ctx["saved_job_ids"] = set(
                SavedJob.objects.filter(candidate=self.request.user).values_list("job_id", flat=True)
            )
        return ctx


class JobDetailView(LoginRequiredMixin, DetailView):
    model = Job
    template_name = "jobs/detail.html"
    context_object_name = "job"

    def get_queryset(self):
        if self.request.user.is_recruiter:
            return Job.objects.filter(recruiter=self.request.user)
        return Job.objects.filter(status=Job.Status.PUBLISHED)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        if self.request.user.is_candidate:
            ctx["existing_application"] = Application.objects.filter(
                job=self.object, candidate=self.request.user
            ).first()
            ctx["is_saved"] = SavedJob.objects.filter(
                candidate=self.request.user, job=self.object
            ).exists()
            ctx["candidate_resumes"] = CandidateResume.objects.filter(candidate=self.request.user)
        else:
            ctx["recent_applicants"] = (
                self.object.applications.select_related("candidate").order_by("-ats_score")[:10]
            )
        return ctx


class JobCreateView(RecruiterRequiredMixin, CreateView):
    model = Job
    form_class = JobForm
    template_name = "jobs/form.html"
    success_url = reverse_lazy("jobs:list")

    def form_valid(self, form):
        form.instance.recruiter = self.request.user
        messages.success(self.request, f"Job '{form.instance.title}' created successfully.")
        return super().form_valid(form)


class JobUpdateView(RecruiterRequiredMixin, UpdateView):
    model = Job
    form_class = JobForm
    template_name = "jobs/form.html"

    def get_queryset(self):
        return Job.objects.filter(recruiter=self.request.user)

    def get_success_url(self):
        return reverse_lazy("jobs:detail", kwargs={"pk": self.object.pk})

    def form_valid(self, form):
        messages.success(self.request, f"Job '{form.instance.title}' updated.")
        return super().form_valid(form)


class JobDeleteView(RecruiterRequiredMixin, DeleteView):
    model = Job
    template_name = "jobs/confirm_delete.html"
    success_url = reverse_lazy("jobs:list")

    def get_queryset(self):
        return Job.objects.filter(recruiter=self.request.user)

    def form_valid(self, form):
        messages.success(self.request, f"Job '{self.object.title}' deleted.")
        return super().form_valid(form)


class JobToggleStatusView(RecruiterRequiredMixin, View):
    """Publish or close a recruiter's own job."""

    def post(self, request, pk):
        job = get_object_or_404(Job, pk=pk, recruiter=request.user)
        target = request.POST.get("status")
        if target in (Job.Status.PUBLISHED, Job.Status.CLOSED, Job.Status.DRAFT):
            job.status = target
            job.save(update_fields=["status", "updated_at"])
            messages.success(request, f"Job '{job.title}' is now {job.get_status_display()}.")
        return redirect("jobs:detail", pk=job.pk)


class SavedJobsListView(CandidateRequiredMixin, ListView):
    """Display candidate's saved/bookmarked jobs."""

    model = SavedJob
    template_name = "jobs/saved_list.html"
    context_object_name = "saved_jobs"
    paginate_by = 12

    def get_queryset(self):
        return (
            SavedJob.objects.filter(candidate=self.request.user)
            .select_related("job", "job__recruiter")
        )

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["applied_job_ids"] = set(
            Application.objects.filter(candidate=self.request.user).values_list("job_id", flat=True)
        )
        ctx["today"] = timezone.localdate()
        return ctx


class ToggleSavedJobView(CandidateRequiredMixin, View):
    """Bookmark or unbookmark a published job."""

    def post(self, request, pk):
        job = get_object_or_404(Job, pk=pk, status=Job.Status.PUBLISHED)
        saved = SavedJob.objects.filter(candidate=request.user, job=job).first()
        if saved:
            saved.delete()
            messages.info(request, f"Removed '{job.title}' from saved jobs.")
        else:
            SavedJob.objects.get_or_create(candidate=request.user, job=job)
            messages.success(request, f"Saved '{job.title}' to your bookmarks.")
        next_url = request.POST.get("next") or request.META.get("HTTP_REFERER")
        return redirect(next_url or "jobs:detail", pk=job.pk)


class JobRecommendationsView(CandidateRequiredMixin, TemplateView):
    """Personalized ML-powered job recommendations for candidates."""

    template_name = "jobs/recommendations.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        profile = get_or_create_candidate_profile(self.request.user)
        ctx["recommendations"] = get_job_recommendations(self.request.user, profile)
        ctx["saved_job_ids"] = set(
            SavedJob.objects.filter(candidate=self.request.user).values_list("job_id", flat=True)
        )
        return ctx


class HideRecommendationView(CandidateRequiredMixin, View):
    """Hide an irrelevant job recommendation for this candidate."""

    def post(self, request, pk):
        job = get_object_or_404(Job, pk=pk)
        HiddenRecommendation.objects.get_or_create(candidate=request.user, job=job)
        messages.info(request, f"Hid '{job.title}' from your recommendations.")
        return redirect("jobs:recommendations")
