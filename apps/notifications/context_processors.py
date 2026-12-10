from __future__ import annotations

def notifications_context(request):
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return {'nav_unread_notifications': 0}
    try:
        count = request.user.notifications.filter(is_read=False).count()
    except Exception:
        count = 0
    return {'nav_unread_notifications': count}
