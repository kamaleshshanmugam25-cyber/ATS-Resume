import json
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Avg, Count
from django.db.models.functions import TruncMonth
from django.shortcuts import redirect
from django.views import View
from django.views.generic import TemplateView

from django.utils import timezone
from ai.services.profile_completion_service import compute_profile_completion
from apps.accounts.mixins import CandidateRequiredMixin, RecruiterRequiredMixin
from apps.accounts.models import get_or_create_candidate_profile
from apps.applications.models import Application, Interview
from apps.jobs.models import Job, SavedJob


class DashboardHomeView(View):
    """Route authenticated users to their role-specific dashboard."""

    def get(self, request):
        if not request.user.is_authenticated:
            return redirect("accounts:login")
        if request.user.is_recruiter:
            return redirect("dashboard:recruiter")
        return redirect("dashboard:candidate")


class RecruiterDashboardView(RecruiterRequiredMixin, TemplateView):
    template_name = "dashboard/recruiter_dashboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user

        jobs_qs = Job.objects.filter(recruiter=user)
        apps_qs = Application.objects.filter(job__recruiter=user).select_related("job", "candidate")

        total_active_jobs = jobs_qs.filter(status=Job.Status.PUBLISHED).count()
        total_applications = apps_qs.count()
        total_candidates = apps_qs.values("candidate_id").distinct().count()
        shortlisted_count = apps_qs.filter(status=Application.Status.SHORTLISTED).count()
        interviews_count = apps_qs.filter(status=Application.Status.INTERVIEW).count()
        hired_count = apps_qs.filter(status=Application.Status.HIRED).count()
        avg_ats = apps_qs.aggregate(avg=Avg("ats_score"))["avg"] or 0.0

        # 1. Pipeline stage distribution
        stage_counts = {
            row["status"]: row["count"]
            for row in apps_qs.values("status").annotate(count=Count("id"))
        }
        pipeline_labels = [label for _, label in Application.Status.choices]
        pipeline_values = [stage_counts.get(key, 0) for key, _ in Application.Status.choices]

        # 2. Monthly application statistics
        monthly_qs = (
            apps_qs.annotate(month=TruncMonth("applied_at"))
            .values("month")
            .annotate(count=Count("id"))
            .order_by("month")
        )
        monthly_labels = [
            row["month"].strftime("%b %Y") for row in monthly_qs if row["month"]
        ]
        monthly_values = [row["count"] for row in monthly_qs if row["month"]]

        # 3. Job-wise candidate distribution
        job_dist_qs = (
            jobs_qs.annotate(app_count=Count("applications"))
            .order_by("-app_count", "-created_at")[:6]
        )
        job_labels = [j.title[:24] for j in job_dist_qs]
        job_values = [j.app_count for j in job_dist_qs]

        # 4. ATS score distribution buckets
        score_buckets = [
            apps_qs.filter(ats_score__lt=40).count(),
            apps_qs.filter(ats_score__gte=40, ats_score__lt=60).count(),
            apps_qs.filter(ats_score__gte=60, ats_score__lt=80).count(),
            apps_qs.filter(ats_score__gte=80).count(),
        ]

        ctx.update(
            {
                "total_active_jobs": total_active_jobs,
                "total_applications": total_applications,
                "total_candidates": total_candidates,
                "shortlisted_count": shortlisted_count,
                "interviews_count": interviews_count,
                "hired_count": hired_count,
                "avg_ats_score": round(avg_ats, 1),
                "upcoming_interviews": Interview.objects.filter(
                    recruiter=user,
                    scheduled_date__gte=timezone.localdate(),
                    status__in=[
                        Interview.Status.SCHEDULED,
                        Interview.Status.CONFIRMED,
                        Interview.Status.RESCHEDULED,
                    ],
                ).select_related("application__job", "candidate")[:5],
                "recent_applications": apps_qs.order_by("-applied_at")[:6],
                "recent_jobs": jobs_qs.annotate(app_count=Count("applications")).order_by("-created_at")[:5],
                "top_candidates": apps_qs.order_by("-ats_score")[:5],
                "chart_pipeline_json": json.dumps({"labels": pipeline_labels, "values": pipeline_values}),
                "chart_monthly_json": json.dumps({"labels": monthly_labels, "values": monthly_values}),
                "chart_jobs_json": json.dumps({"labels": job_labels, "values": job_values}),
                "chart_scores_json": json.dumps(
                    {
                        "labels": ["0-39", "40-59", "60-79", "80-100"],
                        "values": score_buckets,
                    }
                ),
            }
        )
        return ctx


class CandidateDashboardView(CandidateRequiredMixin, TemplateView):
    template_name = "dashboard/candidate_dashboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        my_apps = Application.objects.filter(candidate=user).select_related("job").order_by("-applied_at")

        avg_ats = my_apps.aggregate(avg=Avg("ats_score"))["avg"] or 0.0
        active_apps = my_apps.exclude(
            status__in=[Application.Status.REJECTED, Application.Status.HIRED]
        ).count()
        interview_apps = my_apps.filter(status=Application.Status.INTERVIEW).count()

        applied_job_ids = set(my_apps.values_list("job_id", flat=True))
        open_jobs = (
            Job.objects.filter(status=Job.Status.PUBLISHED)
            .exclude(id__in=applied_job_ids)
            .order_by("-created_at")[:6]
        )

        profile = get_or_create_candidate_profile(user)
        profile_completion = compute_profile_completion(user, profile)
        saved_jobs_count = SavedJob.objects.filter(candidate=user).count()
        upcoming_interviews = Interview.objects.filter(
            candidate=user,
            scheduled_date__gte=timezone.localdate(),
            status__in=[
                Interview.Status.SCHEDULED,
                Interview.Status.CONFIRMED,
                Interview.Status.RESCHEDULED,
            ],
        ).select_related("application__job")[:5]

        ctx.update(
            {
                "total_applied": my_apps.count(),
                "active_apps_count": active_apps,
                "interview_count": interview_apps,
                "avg_ats_score": round(avg_ats, 1),
                "recent_applications": my_apps[:6],
                "open_jobs": open_jobs,
                "profile_completion": profile_completion,
                "saved_jobs_count": saved_jobs_count,
                "upcoming_interviews": upcoming_interviews,
            }
        )
        return ctx
