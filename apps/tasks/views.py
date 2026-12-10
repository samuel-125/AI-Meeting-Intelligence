from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.analysis.models import MeetingActionItem
from .forms import TaskCommentForm, TaskForm
from .models import Task, TaskActivity
from .services import TaskConversionError, _log, convert_action_item_to_task
from apps.notifications.services import notify_user
from apps.notifications.models import Notification


def _scoped_tasks(user):
    qs = Task.objects.select_related('organization','meeting','assigned_to','created_by','source_action_item')
    if user.is_super_admin:
        return qs
    if not user.organization_id:
        return qs.none()
    return qs.filter(organization_id=user.organization_id)


def _can_manage(user, task: Task):
    return user.is_super_admin or (user.organization_id == task.organization_id and (getattr(user,'is_org_manager',False) or task.created_by_id == user.id or task.assigned_to_id == user.id))


def _require_manage(request, task):
    if not _can_manage(request.user, task):
        raise PermissionDenied('You do not have permission to modify this task.')


@login_required
@require_GET
def task_dashboard(request):
    qs = _scoped_tasks(request.user)
    today = timezone.localdate()
    stats = {
        'total': qs.count(),
        'pending': qs.filter(status=Task.Status.TODO).count(),
        'in_progress': qs.filter(status=Task.Status.IN_PROGRESS).count(),
        'completed': qs.filter(status=Task.Status.COMPLETED).count(),
        'overdue': qs.filter(due_date__lt=today).exclude(status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED]).count(),
    }
    tasks = qs
    q = (request.GET.get('q') or '').strip()
    status = request.GET.get('status') or ''
    priority = request.GET.get('priority') or ''
    mine = request.GET.get('mine') or ''
    due = request.GET.get('due') or ''
    if q: tasks = tasks.filter(Q(title__icontains=q)|Q(description__icontains=q))
    if status: tasks = tasks.filter(status=status)
    if priority: tasks = tasks.filter(priority=priority)
    if mine == '1': tasks = tasks.filter(assigned_to=request.user)
    if due == 'overdue': tasks = tasks.filter(due_date__lt=today).exclude(status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED])
    if due == 'upcoming': tasks = tasks.filter(due_date__gte=today).exclude(status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED])
    if due == 'none': tasks = tasks.filter(due_date__isnull=True)
    if due == 'completed': tasks = tasks.filter(status=Task.Status.COMPLETED)
    tasks = tasks.order_by('due_date','-created_at')[:200]
    return render(request, 'tasks/dashboard.html', {'tasks': tasks, 'stats': stats, 'q': q, 'status_filter': status, 'priority_filter': priority, 'mine': mine, 'due': due, 'status_choices': Task.Status.choices, 'priority_choices': Task.Priority.choices})


@login_required
@require_http_methods(['GET','POST'])
def task_create(request):
    if not request.user.is_super_admin and not request.user.organization_id:
        raise PermissionDenied('No organization.')
    form = TaskForm(request.POST or None, organization=getattr(request.user,'organization',None))
    if request.method == 'POST' and form.is_valid():
        task = form.save(commit=False)
        task.organization = request.user.organization
        task.created_by = request.user
        if task.assigned_to and task.assigned_to.organization_id != task.organization_id:
            form.add_error('assigned_to', 'Assignee must belong to the same organization.')
        else:
            if task.status == Task.Status.COMPLETED:
                task.completed_at = timezone.now()
            task.save()
            _log(task, actor=request.user, action='created')
            if task.assigned_to:
                _log(task, actor=request.user, action='assigned', field_name='assigned_to', new_value=str(task.assigned_to_id))
                notify_user(recipient=task.assigned_to, organization=task.organization, actor=request.user, task=task, meeting=task.meeting, notification_type=Notification.Type.TASK_ASSIGNED, title='Task assigned to you', message=f'You were assigned task: {task.title}')
            messages.success(request, 'Task created.')
            return redirect('tasks:task_detail', task_id=task.pk)
    return render(request, 'tasks/task_form.html', {'form': form, 'mode': 'create'})


@login_required
@require_http_methods(['GET','POST'])
def task_edit(request, task_id):
    task = get_object_or_404(_scoped_tasks(request.user), pk=task_id)
    _require_manage(request, task)
    old = {'title': task.title, 'description': task.description, 'assigned_to': str(task.assigned_to_id or ''), 'due_date': str(task.due_date or ''), 'priority': task.priority, 'status': task.status}
    form = TaskForm(request.POST or None, instance=task, organization=task.organization)
    if request.method == 'POST' and form.is_valid():
        updated = form.save(commit=False)
        if updated.assigned_to and updated.assigned_to.organization_id != task.organization_id:
            form.add_error('assigned_to', 'Assignee must belong to the same organization.')
        else:
            if old['status'] != updated.status:
                if updated.status == Task.Status.COMPLETED and not updated.completed_at:
                    updated.completed_at = timezone.now()
                if old['status'] == Task.Status.COMPLETED and updated.status != Task.Status.COMPLETED:
                    updated.completed_at = None
            updated.save()
            for field in ['title','description','assigned_to','due_date','priority','status']:
                new_val = str(getattr(updated, f'{field}_id', None) if field=='assigned_to' else getattr(updated, field) or '')
                if old[field] != new_val:
                    _log(task, actor=request.user, action=f'{field}_changed', field_name=field, old_value=old[field], new_value=new_val)
            # Notifications for key changes
            if old['assigned_to'] != str(updated.assigned_to_id or '') and updated.assigned_to_id:
                notify_user(recipient=updated.assigned_to, organization=updated.organization, actor=request.user, task=updated, meeting=updated.meeting, notification_type=Notification.Type.TASK_ASSIGNED, title='Task assigned to you', message=f'You were assigned task: {updated.title}')
            if old['status'] != str(updated.status or ''):
                recipients = [r for r in [updated.assigned_to, updated.created_by] if r]
                ntype = Notification.Type.TASK_COMPLETED if updated.status == Task.Status.COMPLETED else Notification.Type.SYSTEM
                title = 'Task completed' if updated.status == Task.Status.COMPLETED else 'Task status updated'
                msg = f'Task "{updated.title}" status changed to {updated.get_status_display()}.'
                for r in recipients:
                    notify_user(recipient=r, organization=updated.organization, actor=request.user, task=updated, meeting=updated.meeting, notification_type=ntype, title=title, message=msg, dedupe_key='')
            messages.success(request, 'Task updated.')
            return redirect('tasks:task_detail', task_id=task.pk)
    return render(request, 'tasks/task_form.html', {'form': form, 'mode': 'edit', 'task': task})


@login_required
@require_GET
def task_detail(request, task_id):
    task = get_object_or_404(_scoped_tasks(request.user), pk=task_id)
    comment_form = TaskCommentForm()
    return render(request, 'tasks/task_detail.html', {'task': task, 'comments': task.comments.select_related('author').all(), 'activities': task.activities.select_related('actor').all()[:50], 'comment_form': comment_form, 'can_manage': _can_manage(request.user, task)})


@login_required
@require_POST
def task_add_comment(request, task_id):
    task = get_object_or_404(_scoped_tasks(request.user), pk=task_id)
    _require_manage(request, task)
    form = TaskCommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.task = task
        comment.author = request.user
        comment.save()
        _log(task, actor=request.user, action='comment_added', new_value=('blocker' if comment.is_blocker else 'comment'))
        if task.assigned_to_id:
            notify_user(recipient=task.assigned_to, organization=task.organization, actor=request.user, task=task, meeting=task.meeting, notification_type=Notification.Type.TASK_COMMENT, title='New task comment', message=f'A comment was added to: {task.title}')
        if task.created_by_id and task.created_by_id != task.assigned_to_id:
            notify_user(recipient=task.created_by, organization=task.organization, actor=request.user, task=task, meeting=task.meeting, notification_type=Notification.Type.TASK_COMMENT, title='New task comment', message=f'A comment was added to: {task.title}')
        messages.success(request, 'Comment added.')
    else:
        messages.error(request, 'Comment cannot be empty.')
    return redirect('tasks:task_detail', task_id=task.pk)


@login_required
@require_POST
def task_quick_status(request, task_id):
    task = get_object_or_404(_scoped_tasks(request.user), pk=task_id)
    _require_manage(request, task)
    new_status = request.POST.get('status')
    if new_status not in Task.Status.values:
        messages.error(request, 'Invalid status.')
        return redirect('tasks:task_detail', task_id=task.pk)
    old = task.status
    if old != new_status:
        task.status = new_status
        if new_status == Task.Status.COMPLETED:
            task.completed_at = timezone.now()
        elif old == Task.Status.COMPLETED:
            task.completed_at = None
        task.save(update_fields=['status','completed_at','updated_at'])
        _log(task, actor=request.user, action='status_changed', field_name='status', old_value=old, new_value=new_status)
        if new_status == Task.Status.COMPLETED:
            for recipient in [task.created_by, task.assigned_to]:
                if recipient:
                    notify_user(recipient=recipient, organization=task.organization, actor=request.user, task=task, meeting=task.meeting, notification_type=Notification.Type.TASK_COMPLETED, title='Task completed', message=f'Task completed: {task.title}')
        if new_status != old and task.assigned_to:
            notify_user(recipient=task.assigned_to, organization=task.organization, actor=request.user, task=task, meeting=task.meeting, notification_type=Notification.Type.TASK_ASSIGNED, title='Task updated', message=f'Task status changed to {task.get_status_display()}: {task.title}', dedupe_key='')
        messages.success(request, 'Task status updated.')
    return redirect('tasks:task_detail', task_id=task.pk)


@login_required
@require_POST
def convert_action_item(request, action_item_id):
    action_item = get_object_or_404(MeetingActionItem.objects.select_related('meeting','organization'), pk=action_item_id)
    if not request.user.is_super_admin and action_item.organization_id != request.user.organization_id:
        raise PermissionDenied('No access.')
    if not (request.user.is_super_admin or getattr(request.user,'is_org_manager',False) or action_item.meeting.created_by_id == request.user.id):
        raise PermissionDenied('You do not have permission to convert this action item.')
    try:
        assigned_to = None
        # do not guess owner; leave unassigned
        task = convert_action_item_to_task(action_item=action_item, actor=request.user, assigned_to=assigned_to)
        messages.success(request, 'Approved action item converted to task.')
        return redirect('tasks:task_detail', task_id=task.pk)
    except TaskConversionError as exc:
        messages.error(request, str(exc))
        return redirect('analysis:action_items_review', job_id=action_item.analysis_id)
