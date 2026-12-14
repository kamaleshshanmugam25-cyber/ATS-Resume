from django.conf import settings
from django.db import models

from apps.jobs.models import Job


class CandidateResume(models.Model):
    """Dedicated candidate resume library supporting multiple resumes and default selection."""

    candidate = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="resumes",
    )
    name = models.CharField(max_length=200)
    file = models.FileField(upload_to="resumes/library/%Y/%m/")
    file_type = models.CharField(max_length=20, blank=True)
    file_size = models.PositiveIntegerField(default=0)
    file_hash = models.CharField(max_length=64, blank=True, db_index=True)
    extracted_text = models.TextField(blank=True)
    extracted_entities = models.JSONField(default=dict, blank=True)
    is_default = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_default", "-updated_at"]
        indexes = [
            models.Index(fields=["candidate", "is_default"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.candidate.username})"


class Application(models.Model):
    """Candidate application to a job with explainable AI/ML ATS analysis."""

    class Status(models.TextChoices):
        APPLIED = "applied", "Applied"
        UNDER_REVIEW = "under_review", "Under Review"
        SCREENING = "screening", "Screening"
        SHORTLISTED = "shortlisted", "Shortlisted"
        INTERVIEW = "interview", "Interview Scheduled"
        INTERVIEW_COMPLETED = "interview_completed", "Interview Completed"
        OFFER = "offer", "Offer / Selected"
        HIRED = "hired", "Hired"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    job = models.ForeignKey(
        Job,
        on_delete=models.CASCADE,
        related_name="applications",
    )
    candidate = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="applications",
    )
    candidate_resume = models.ForeignKey(
        CandidateResume,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="applications",
    )
    resume = models.FileField(upload_to="resumes/%Y/%m/")
    resume_snapshot_name = models.CharField(max_length=255, blank=True)
    resume_hash = models.CharField(max_length=64, blank=True, db_index=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.APPLIED,
        db_index=True,
    )
    ats_score = models.FloatField(default=0.0, db_index=True)
    predicted_category = models.CharField(max_length=120, blank=True, db_index=True)
    category_confidence = models.FloatField(default=0.0)
    score_breakdown = models.JSONField(default=dict, blank=True)
    matched_skills = models.JSONField(default=list, blank=True)
    missing_skills = models.JSONField(default=list, blank=True)
    extracted_entities = models.JSONField(default=dict, blank=True)
    suggestions = models.JSONField(default=list, blank=True)
    is_bulk_imported = models.BooleanField(default=False)
    applied_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-ats_score", "-applied_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["job", "candidate"],
                name="unique_application_per_job_candidate",
            )
        ]
        indexes = [
            models.Index(fields=["job", "status"]),
            models.Index(fields=["job", "-ats_score"]),
            models.Index(fields=["candidate", "-applied_at"]),
        ]

    @property
    def candidate_display_name(self) -> str:
        entities = self.extracted_entities or {}
        extracted_name = entities.get("name")
        if self.is_bulk_imported and extracted_name:
            return extracted_name
        return self.candidate.full_name

    def __str__(self) -> str:
        return f"{self.candidate_display_name} -> {self.job.title} ({self.ats_score:.1f})"


class ApplicationNote(models.Model):
    """Recruiter notes and stage activity history on an application."""

    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name="notes",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="application_notes",
    )
    note = models.TextField()
    is_activity = models.BooleanField(default=False)
    is_visible_to_candidate = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Note by {self.author.full_name} on #{self.application_id}"


class BulkUploadBatch(models.Model):
    """Batch record for HR bulk resume uploads."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        PARTIAL = "partial", "Completed with Errors"
        FAILED = "failed", "Failed"

    recruiter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bulk_batches",
    )
    job = models.ForeignKey(
        Job,
        on_delete=models.CASCADE,
        related_name="bulk_batches",
    )
    total_files = models.PositiveIntegerField(default=0)
    successful_files = models.PositiveIntegerField(default=0)
    failed_files = models.PositiveIntegerField(default=0)
    duplicate_files = models.PositiveIntegerField(default=0)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def processed_count(self) -> int:
        return self.successful_files + self.failed_files + self.duplicate_files

    @property
    def remaining_files(self) -> int:
        return max(0, self.total_files - self.processed_count)

    def __str__(self) -> str:
        return f"Batch #{self.id} for {self.job.title} ({self.get_status_display()})"


class BulkResumeItem(models.Model):
    """Individual resume item within a BulkUploadBatch."""

    class ProcessingStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        DUPLICATE = "duplicate", "Duplicate"

    batch = models.ForeignKey(
        BulkUploadBatch,
        on_delete=models.CASCADE,
        related_name="items",
    )
    file = models.FileField(
        upload_to="resumes/bulk/%Y/%m/",
        blank=True,
        null=True,
    )
    original_filename = models.CharField(max_length=255)
    file_size = models.PositiveIntegerField(default=0)
    file_hash = models.CharField(max_length=64, blank=True, db_index=True)
    processing_status = models.CharField(
        max_length=20,
        choices=ProcessingStatus.choices,
        default=ProcessingStatus.PENDING,
        db_index=True,
    )
    error_message = models.TextField(blank=True)
    application = models.ForeignKey(
        Application,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bulk_items",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["batch", "processing_status"]),
        ]

    def __str__(self) -> str:
        return f"{self.original_filename} ({self.get_processing_status_display()})"


class Interview(models.Model):
    """Interview scheduling and candidate invitation management."""

    class InterviewType(models.TextChoices):
        TECHNICAL = "technical", "Technical Interview"
        HR = "hr", "HR Interview"
        MANAGERIAL = "managerial", "Managerial Interview"
        FINAL = "final", "Final Interview"
        SCREENING = "screening", "Screening Interview"
        CUSTOM = "custom", "Custom Interview"

    class InterviewMode(models.TextChoices):
        ONLINE = "online", "Online"
        IN_PERSON = "in_person", "In-person"
        PHONE = "phone", "Phone"

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        CONFIRMED = "confirmed", "Confirmed"
        RESCHEDULED = "rescheduled", "Rescheduled"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        NO_SHOW = "no_show", "No-show"

    class CandidateResponse(models.TextChoices):
        PENDING = "pending", "Pending Response"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        RESCHEDULE_REQUESTED = "reschedule_requested", "Reschedule Requested"

    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name="interviews",
    )
    recruiter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="recruiter_interviews",
    )
    candidate = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="candidate_interviews",
    )
    interview_type = models.CharField(
        max_length=20,
        choices=InterviewType.choices,
        default=InterviewType.TECHNICAL,
    )
    custom_type_label = models.CharField(max_length=100, blank=True)
    interview_mode = models.CharField(
        max_length=20,
        choices=InterviewMode.choices,
        default=InterviewMode.ONLINE,
    )
    scheduled_date = models.DateField(db_index=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    location_or_link = models.CharField(max_length=255)
    interviewer_name = models.CharField(max_length=150)
    instructions = models.TextField(blank=True)
    internal_notes = models.TextField(blank=True)
    result_notes = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.SCHEDULED,
        db_index=True,
    )
    candidate_response = models.CharField(
        max_length=25,
        choices=CandidateResponse.choices,
        default=CandidateResponse.PENDING,
    )
    candidate_response_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["scheduled_date", "start_time"]
        indexes = [
            models.Index(fields=["recruiter", "scheduled_date", "status"]),
            models.Index(fields=["candidate", "scheduled_date", "status"]),
        ]

    @property
    def display_type(self) -> str:
        if self.interview_type == self.InterviewType.CUSTOM and self.custom_type_label:
            return self.custom_type_label
        return self.get_interview_type_display()

    def __str__(self) -> str:
        return f"{self.display_type} for {self.application.candidate_display_name} on {self.scheduled_date}"
