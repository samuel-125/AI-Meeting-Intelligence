from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import Notification


@login_required
@require_GET
def notification_list(request):
    qs = Notification.objects.filter(recipient=request.user, organization=request.user.organization) if request.user.organization_id else Notification.objects.filter(recipient=request.user)
    status = request.GET.get('status')
    if status == 'unread':
        qs = qs.filter(is_read=False)
    elif status == 'read':
        qs = qs.filter(is_read=True)
    notifications = qs.select_related('meeting', 'task')[:200]
    return render(request, 'notifications/list.html', {'notifications': notifications, 'status_filter': status or ''})


@login_required
@require_POST
def mark_read(request, notification_id):
    n = get_object_or_404(Notification, pk=notification_id, recipient=request.user)
    n.mark_read()
    return redirect('notifications:list')


@login_required
@require_POST
def mark_all_read(request):
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True, read_at=timezone.now())
    messages.success(request, 'All notifications marked as read.')
    return redirect('notifications:list')


@login_required
@require_POST
def delete_notification(request, notification_id):
    n = get_object_or_404(Notification, pk=notification_id, recipient=request.user)
    n.delete()
    messages.success(request, 'Notification deleted.')
    return redirect('notifications:list')
