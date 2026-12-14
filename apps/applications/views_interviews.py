from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import ListView

from apps.accounts.mixins import CandidateRequiredMixin, RecruiterRequiredMixin
from apps.applications.forms import InterviewScheduleForm
from apps.applications.models import Application, ApplicationNote, Interview
from apps.notifications.models import Notification


def _notify_interview_event(recipient, title: str, message: str, link: str):
    """Create an in-app notification and send email via configured backend."""
    Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        notification_type=Notification.NotificationType.INTERVIEW_SCHEDULED,
        link=link,
    )
    if recipient.email:
        send_mail(
            subject=title,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient.email],
            fail_silently=True,
        )


def _has_interview_conflict(recruiter, candidate, scheduled_date, start_time, end_time, exclude_id=None) -> bool:
    """Check if either recruiter or candidate has an overlapping active interview."""
    active_statuses = [
        Interview.Status.SCHEDULED,
        Interview.Status.CONFIRMED,
        Interview.Status.RESCHEDULED,
    ]
    qs = Interview.objects.filter(
        scheduled_date=scheduled_date,
        status__in=active_statuses,
        start_time__lt=end_time,
        end_time__gt=start_time,
    ).filter(Q(recruiter=recruiter) | Q(candidate=candidate))
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    return qs.exists()


class InterviewListView(LoginRequiredMixin, ListView):
    """List upcoming and completed interviews for the current Recruiter or Candidate."""

    model = Interview
    template_name = "applications/interviews.html"
    context_object_name = "interviews"

    def get_queryset(self):
        user = self.request.user
        qs = Interview.objects.select_related("application", "application__job", "candidate", "recruiter")
        if user.is_recruiter:
            return qs.filter(recruiter=user)
        return qs.filter(candidate=user)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        today = timezone.localdate()
        all_items = list(self.get_queryset())
        ctx["upcoming_interviews"] = [
            i for i in all_items
            if i.status in (Interview.Status.SCHEDULED, Interview.Status.CONFIRMED, Interview.Status.RESCHEDULED)
            and i.scheduled_date >= today
        ]
        ctx["completed_or_past_interviews"] = [
            i for i in all_items if i not in ctx["upcoming_interviews"]
        ]
        return ctx


class ScheduleInterviewView(RecruiterRequiredMixin, View):
    """Schedule an interview for a candidate application with conflict prevention."""

    def post(self, request, app_id):
        app = get_object_or_404(Application.objects.select_related("job", "candidate"), pk=app_id)
        if app.job.recruiter_id != request.user.id:
            raise PermissionDenied("You do not own this job.")

        form = InterviewScheduleForm(request.POST)
        if not form.is_valid():
            for field, errs in form.errors.items():
                messages.error(request, f"{field}: {'; '.join(errs)}")
            return redirect("applications:detail", pk=app.pk)

        cd = form.cleaned_data
        if _has_interview_conflict(
            request.user, app.candidate, cd["scheduled_date"], cd["start_time"], cd["end_time"]
        ):
            messages.error(
                request,
                "Interview time conflict detected for this date and time range. Please choose another slot.",
            )
            return redirect("applications:detail", pk=app.pk)

        interview = form.save(commit=False)
        interview.application = app
        interview.recruiter = request.user
        interview.candidate = app.candidate
        interview.status = Interview.Status.SCHEDULED
        interview.save()

        if app.status in (
            Application.Status.APPLIED,
            Application.Status.UNDER_REVIEW,
            Application.Status.SCREENING,
            Application.Status.SHORTLISTED,
        ):
            app.status = Application.Status.INTERVIEW
            app.save(update_fields=["status", "updated_at"])

        ApplicationNote.objects.create(
            application=app,
            author=request.user,
            note=f"Scheduled {interview.display_type} ({interview.get_interview_mode_display()}) for {interview.scheduled_date} {interview.start_time}-{interview.end_time}.",
            is_activity=True,
            is_visible_to_candidate=True,
        )

        _notify_interview_event(
            recipient=app.candidate,
            title=f"Interview Invitation: {app.job.title}",
            message=(
                f"You are invited to a {interview.display_type} ({interview.get_interview_mode_display()}) "
                f"on {interview.scheduled_date} from {interview.start_time} to {interview.end_time}. "
                f"Location/Link: {interview.location_or_link}"
            ),
            link=reverse("applications:interviews"),
        )

        messages.success(request, "Interview scheduled and candidate notified.")
        return redirect("applications:detail", pk=app.pk)


class UpdateInterviewView(RecruiterRequiredMixin, View):
    """Reschedule, cancel, mark completed/no-show, or update interview results."""

    def post(self, request, pk):
        interview = get_object_or_404(
            Interview.objects.select_related("application", "application__job", "candidate"),
            pk=pk,
            recruiter=request.user,
        )
        action = request.POST.get("action", "update_status")

        if action == "reschedule":
            new_date = request.POST.get("scheduled_date")
            new_start = request.POST.get("start_time")
            new_end = request.POST.get("end_time")
            new_link = request.POST.get("location_or_link", interview.location_or_link)
            form = InterviewScheduleForm(
                {
                    "interview_type": interview.interview_type,
                    "custom_type_label": interview.custom_type_label,
                    "interview_mode": interview.interview_mode,
                    "scheduled_date": new_date,
                    "start_time": new_start,
                    "end_time": new_end,
                    "location_or_link": new_link,
                    "interviewer_name": interview.interviewer_name,
                    "instructions": interview.instructions,
                    "internal_notes": interview.internal_notes,
                }
            )
            if not form.is_valid():
                messages.error(request, "Invalid reschedule date or time.")
                return redirect("applications:interviews")
            cd = form.cleaned_data
            if _has_interview_conflict(
                request.user,
                interview.candidate,
                cd["scheduled_date"],
                cd["start_time"],
                cd["end_time"],
                exclude_id=interview.pk,
            ):
                messages.error(request, "Reschedule conflicts with an existing interview slot.")
                return redirect("applications:interviews")

            interview.scheduled_date = cd["scheduled_date"]
            interview.start_time = cd["start_time"]
            interview.end_time = cd["end_time"]
            interview.location_or_link = cd["location_or_link"]
            interview.status = Interview.Status.RESCHEDULED
            interview.candidate_response = Interview.CandidateResponse.PENDING
            interview.save()

            _notify_interview_event(
                recipient=interview.candidate,
                title=f"Interview Rescheduled: {interview.application.job.title}",
                message=f"Your interview has been rescheduled to {interview.scheduled_date} ({interview.start_time}-{interview.end_time}).",
                link=reverse("applications:interviews"),
            )
            messages.success(request, "Interview rescheduled and candidate notified.")
            return redirect("applications:interviews")

        new_status = request.POST.get("status")
        result_notes = request.POST.get("result_notes", "").strip()
        valid_statuses = dict(Interview.Status.choices)
        if new_status in valid_statuses:
            interview.status = new_status
        if result_notes:
            interview.result_notes = result_notes
        interview.save()

        if new_status == Interview.Status.COMPLETED:
            app = interview.application
            if app.status == Application.Status.INTERVIEW:
                app.status = Application.Status.INTERVIEW_COMPLETED
                app.save(update_fields=["status", "updated_at"])
        elif new_status == Interview.Status.CANCELLED:
            _notify_interview_event(
                recipient=interview.candidate,
                title=f"Interview Cancelled: {interview.application.job.title}",
                message=f"Your interview scheduled for {interview.scheduled_date} has been cancelled.",
                link=reverse("applications:interviews"),
            )

        messages.success(request, f"Interview updated ({interview.get_status_display()}).")
        next_url = request.POST.get("next")
        return redirect(next_url or "applications:interviews")


class RespondInterviewView(CandidateRequiredMixin, View):
    """Allow candidates to accept, decline, or request rescheduling of an interview."""

    def post(self, request, pk):
        interview = get_object_or_404(
            Interview.objects.select_related("application", "application__job", "recruiter"),
            pk=pk,
            candidate=request.user,
        )
        response_choice = request.POST.get("candidate_response")
        note = request.POST.get("candidate_response_note", "").strip()
        valid = dict(Interview.CandidateResponse.choices)
        if response_choice not in valid:
            messages.error(request, "Invalid response option.")
            return redirect("applications:interviews")

        interview.candidate_response = response_choice
        interview.candidate_response_note = note
        if response_choice == Interview.CandidateResponse.ACCEPTED:
            interview.status = Interview.Status.CONFIRMED
        interview.save()

        _notify_interview_event(
            recipient=interview.recruiter,
            title=f"Interview Response: {interview.application.job.title}",
            message=(
                f"{request.user.full_name} responded '{interview.get_candidate_response_display()}' "
                f"for {interview.scheduled_date} {interview.start_time}."
                + (f" Note: {note}" if note else "")
            ),
            link=reverse("applications:interviews"),
        )
        messages.success(request, f"Response recorded: {interview.get_candidate_response_display()}.")
        return redirect("applications:interviews")
