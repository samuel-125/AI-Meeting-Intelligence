from __future__ import annotations

from django.utils import timezone
from django.db import IntegrityError, transaction
from django.urls import reverse

from .models import Notification


def _push_realtime(notification):
    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer
        channel_layer = get_channel_layer()
        if not channel_layer:
            return
        unread = Notification.objects.filter(recipient=notification.recipient, is_read=False).count()
        url = ''
        if notification.task_id:
            url = reverse('tasks:task_detail', kwargs={'task_id': notification.task_id})
        elif notification.meeting_id:
            url = reverse('meetings:meeting_detail', kwargs={'pk': notification.meeting_id})
        async_to_sync(channel_layer.group_send)(
            f'user_notifications_{notification.recipient_id}',
            {
                'type': 'notification.created',
                'id': str(notification.id),
                'title': notification.title,
                'message': notification.message,
                'notification_type': notification.notification_type,
                'created_at': notification.created_at.isoformat() if notification.created_at else None,
                'meeting_id': str(notification.meeting_id) if notification.meeting_id else None,
                'task_id': str(notification.task_id) if notification.task_id else None,
                'url': url,
                'unread_count': unread,
            }
        )
    except Exception:
        # Real-time delivery is best-effort; DB notification remains source of truth.
        return


def _prefs_allow(user, notification_type: str) -> bool:
    if notification_type in {Notification.Type.TASK_ASSIGNED, Notification.Type.TASK_REASSIGNED, Notification.Type.TASK_COMPLETED, Notification.Type.TASK_COMMENT}:
        return getattr(user, 'notify_task_updates', True)
    if notification_type in {Notification.Type.MEETING_CREATED, Notification.Type.MEETING_UPDATED, Notification.Type.MEETING_REMINDER}:
        return getattr(user, 'notify_meeting_updates', True)
    if notification_type in {Notification.Type.TASK_DUE_SOON, Notification.Type.TASK_OVERDUE}:
        return getattr(user, 'notify_reminders', True)
    return True


def notify_user(*, recipient, organization, title, message='', notification_type=Notification.Type.SYSTEM, actor=None, meeting=None, task=None, dedupe_key='', scheduled_for=None):
    if not recipient or not organization:
        return None
    if recipient.organization_id != organization.id and not getattr(recipient, 'is_super_admin', False):
        return None
    if actor and recipient.id == getattr(actor, 'id', None):
        return None
    if not _prefs_allow(recipient, notification_type):
        return None
    try:
        with transaction.atomic():
            n = Notification.objects.create(
                recipient=recipient,
                organization=organization,
                actor=actor,
                title=title[:255],
                message=message or '',
                notification_type=notification_type,
                meeting=meeting,
                task=task,
                dedupe_key=dedupe_key or '',
                scheduled_for=scheduled_for,
            )
        _push_realtime(n)
        return n
    except IntegrityError:
        return None


def notify_users(*, recipients, **kwargs):
    created = []
    for recipient in recipients:
        n = notify_user(recipient=recipient, **kwargs)
        if n:
            created.append(n)
    return created
