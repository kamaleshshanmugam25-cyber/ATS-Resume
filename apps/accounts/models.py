from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Custom user model supporting Recruiter and Candidate roles."""

    class Role(models.TextChoices):
        RECRUITER = "recruiter", "Recruiter"
        CANDIDATE = "candidate", "Candidate"

    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=30, blank=True)
    company = models.CharField(max_length=150, blank=True)
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.CANDIDATE,
        db_index=True,
    )
    profile_image = models.ImageField(upload_to="profiles/", blank=True, null=True)
    headline = models.CharField(max_length=200, blank=True)
    location = models.CharField(max_length=150, blank=True)
    bio = models.TextField(blank=True)
    default_resume = models.FileField(
        upload_to="resumes/profiles/", blank=True, null=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["role", "created_at"]),
        ]

    @property
    def is_recruiter(self) -> bool:
        return self.role == self.Role.RECRUITER

    @property
    def is_candidate(self) -> bool:
        return self.role == self.Role.CANDIDATE

    @property
    def full_name(self) -> str:
        name = f"{self.first_name} {self.last_name}".strip()
        return name or self.username

    def __str__(self) -> str:
        return f"{self.full_name} ({self.get_role_display()})"


class CandidateProfile(models.Model):
    """Structured candidate profile supporting completion tracking, filtering, and recommendations."""

    class Availability(models.TextChoices):
        IMMEDIATE = "immediate", "Immediate"
        TWO_WEEKS = "2_weeks", "2 Weeks Notice"
        ONE_MONTH = "1_month", "1 Month Notice"
        THREE_MONTHS = "3_months", "3 Months Notice"
        NOT_LOOKING = "not_looking", "Not Actively Looking"

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="candidate_profile",
    )
    summary = models.TextField(blank=True)
    education_entries = models.JSONField(default=list, blank=True)
    work_experience_entries = models.JSONField(default=list, blank=True)
    technical_skills = models.JSONField(default=list, blank=True)
    soft_skills = models.JSONField(default=list, blank=True)
    certifications = models.JSONField(default=list, blank=True)
    projects = models.JSONField(default=list, blank=True)
    highest_education = models.CharField(max_length=80, blank=True, db_index=True)
    degree = models.CharField(max_length=150, blank=True)
    experience_years = models.FloatField(null=True, blank=True, db_index=True)
    preferred_locations = models.CharField(max_length=255, blank=True)
    preferred_job_titles = models.CharField(max_length=255, blank=True)
    availability = models.CharField(
        max_length=20,
        choices=Availability.choices,
        default=Availability.IMMEDIATE,
        db_index=True,
    )
    no_work_experience = models.BooleanField(
        default=False,
        help_text="Indicates fresher/student without prior work experience (not penalized).",
    )
    completion_percentage = models.PositiveIntegerField(default=0, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"CandidateProfile({self.user.username}, {self.completion_percentage}%)"


def get_or_create_candidate_profile(user: User) -> CandidateProfile:
    """Safely retrieve or create a CandidateProfile for a candidate user."""
    profile, _ = CandidateProfile.objects.get_or_create(user=user)
    return profile
