from django.conf import settings
from django.db import models


class Job(models.Model):
    """Job posting managed by a recruiter."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        CLOSED = "closed", "Closed"

    class EmploymentType(models.TextChoices):
        FULL_TIME = "full_time", "Full-time"
        PART_TIME = "part_time", "Part-time"
        CONTRACT = "contract", "Contract"
        INTERNSHIP = "internship", "Internship"
        REMOTE = "remote", "Remote"

    recruiter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="jobs",
    )
    title = models.CharField(max_length=200, db_index=True)
    department = models.CharField(max_length=120, blank=True, db_index=True)
    description = models.TextField()
    responsibilities = models.TextField(blank=True)
    required_skills = models.JSONField(default=list, blank=True)
    preferred_skills = models.JSONField(default=list, blank=True)
    min_experience = models.PositiveIntegerField(
        default=0,
        help_text="Minimum years of experience required",
    )
    required_education = models.CharField(max_length=120, blank=True)
    location = models.CharField(max_length=150, db_index=True)
    employment_type = models.CharField(
        max_length=30,
        choices=EmploymentType.choices,
        default=EmploymentType.FULL_TIME,
    )
    salary_range = models.CharField(max_length=100, blank=True)
    benefits = models.TextField(blank=True)
    application_deadline = models.DateField(null=True, blank=True, db_index=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recruiter", "status"]),
            models.Index(fields=["status", "created_at"]),
        ]

    @property
    def skills_display(self) -> str:
        if isinstance(self.required_skills, list):
            return ", ".join(self.required_skills)
        return str(self.required_skills or "")

    def __str__(self) -> str:
        return f"{self.title} ({self.get_status_display()})"


class SavedJob(models.Model):
    """Candidate job bookmark."""

    candidate = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="saved_jobs",
    )
    job = models.ForeignKey(
        Job,
        on_delete=models.CASCADE,
        related_name="saved_by",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["candidate", "job"],
                name="unique_saved_job_per_candidate",
            )
        ]

    def __str__(self) -> str:
        return f"{self.candidate.username} saved {self.job.title}"


class HiddenRecommendation(models.Model):
    """Tracks job recommendations hidden by a candidate."""

    candidate = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hidden_recommendations",
    )
    job = models.ForeignKey(
        Job,
        on_delete=models.CASCADE,
        related_name="hidden_by",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["candidate", "job"],
                name="unique_hidden_rec_per_candidate",
            )
        ]
