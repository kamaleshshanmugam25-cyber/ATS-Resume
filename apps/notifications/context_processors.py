from apps.notifications.models import Notification


def unread_notifications(request):
    """Inject unread notification count and recent notifications into templates."""
    if not request.user.is_authenticated:
        return {"unread_notification_count": 0, "recent_notifications": []}
    qs = Notification.objects.filter(recipient=request.user)
    return {
        "unread_notification_count": qs.filter(is_read=False).count(),
        "recent_notifications": list(qs[:6]),
    }
