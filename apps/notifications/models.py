from django.conf import settings
from django.db import models


class Notification(models.Model):
    """In-app notification for recruiters and candidates."""

    class NotificationType(models.TextChoices):
        APPLICATION_SUBMITTED = "application_submitted", "New Application"
        STATUS_CHANGED = "status_changed", "Status Updated"
        INTERVIEW_SCHEDULED = "interview_scheduled", "Interview Scheduled"
        BULK_COMPLETED = "bulk_completed", "Bulk Upload Completed"
        SYSTEM = "system", "System"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    notification_type = models.CharField(
        max_length=30,
        choices=NotificationType.choices,
        default=NotificationType.SYSTEM,
    )
    link = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "is_read", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} -> {self.recipient.username}"
