from __future__ import annotations
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analysis.models import MeetingActionItem
from .models import Task, TaskActivity, TaskComment
from .services import TaskConversionError, _log, convert_action_item_to_task
from apps.notifications.services import notify_user
from apps.notifications.models import Notification

User = get_user_model()

def scoped(user):
    qs = Task.objects.select_related('assigned_to','meeting','organization','created_by')
    if user.is_super_admin: return qs
    if not user.organization_id: return qs.none()
    return qs.filter(organization_id=user.organization_id)

def can_manage(user, task):
    return user.is_super_admin or (user.organization_id == task.organization_id and (getattr(user,'is_org_manager',False) or task.created_by_id == user.id or task.assigned_to_id == user.id))

def serialize_task(t):
    return {'id':str(t.id),'title':t.title,'description':t.description,'status':t.status,'priority':t.priority,'assigned_to':t.assigned_to_id and str(t.assigned_to_id),'assigned_to_name': t.assigned_to.username if t.assigned_to_id else None,'meeting': str(t.meeting_id) if t.meeting_id else None,'due_date':t.due_date,'original_deadline_text':t.original_deadline_text,'completed_at':t.completed_at,'is_overdue':t.is_overdue,'created_at':t.created_at}

class TaskListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        qs = scoped(request.user)
        q = (request.GET.get('q') or '').strip()
        status_filter = request.GET.get('status')
        priority = request.GET.get('priority')
        assigned_to = request.GET.get('assigned_to')
        mine = request.GET.get('mine')
        due = request.GET.get('due')
        today = timezone.localdate()
        if q: qs = qs.filter(Q(title__icontains=q)|Q(description__icontains=q))
        if status_filter: qs = qs.filter(status=status_filter)
        if priority: qs = qs.filter(priority=priority)
        if assigned_to: qs = qs.filter(assigned_to_id=assigned_to)
        if mine == '1': qs = qs.filter(assigned_to=request.user)
        if due == 'overdue': qs = qs.filter(due_date__lt=today).exclude(status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED])
        if due == 'upcoming': qs = qs.filter(due_date__gte=today).exclude(status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED])
        if due == 'none': qs = qs.filter(due_date__isnull=True)
        qs = qs.order_by('-created_at')
        # simple pagination
        try: page = max(1, int(request.GET.get('page','1')))
        except ValueError: page = 1
        try: page_size = min(100, max(1, int(request.GET.get('page_size','20'))))
        except ValueError: page_size = 20
        start = (page-1)*page_size
        total = qs.count()
        items = [serialize_task(t) for t in qs[start:start+page_size]]
        return Response({'count': total, 'page': page, 'page_size': page_size, 'results': items})

    def post(self, request):
        if not request.user.organization_id and not request.user.is_super_admin:
            return Response({'detail':'No organization.'}, status=400)
        assigned_to = None
        assigned_to_id = request.data.get('assigned_to') or None
        if assigned_to_id:
            assigned_to = get_object_or_404(User, pk=assigned_to_id)
            if not request.user.is_super_admin and assigned_to.organization_id != request.user.organization_id:
                return Response({'detail':'Assigned user must belong to the same organization.'}, status=400)
        title = (request.data.get('title') or '').strip()
        if not title:
            return Response({'detail':'Title is required.'}, status=400)
        status_val = request.data.get('status','todo')
        if status_val not in Task.Status.values: return Response({'detail':'Invalid status.'}, status=400)
        priority = request.data.get('priority','unspecified')
        if priority not in Task.Priority.values: return Response({'detail':'Invalid priority.'}, status=400)
        task = Task.objects.create(
            organization=request.user.organization,
            meeting_id=request.data.get('meeting') or None,
            title=title,
            description=request.data.get('description',''),
            assigned_to=assigned_to,
            created_by=request.user,
            due_date=request.data.get('due_date') or None,
            original_deadline_text=request.data.get('original_deadline_text',''),
            priority=priority,
            status=status_val,
            completed_at=timezone.now() if status_val == Task.Status.COMPLETED else None,
        )
        _log(task, actor=request.user, action='created')
        if assigned_to:
            _log(task, actor=request.user, action='assigned', field_name='assigned_to', new_value=str(assigned_to.id))
            notify_user(recipient=assigned_to, organization=task.organization, actor=request.user, task=task, meeting=task.meeting, notification_type=Notification.Type.TASK_ASSIGNED, title='Task assigned to you', message=f'You were assigned task: {task.title}')
        return Response(serialize_task(task), status=201)

class TaskDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, task_id):
        task = get_object_or_404(scoped(request.user), pk=task_id)
        return Response(serialize_task(task))
    def put(self, request, task_id):
        return self._update(request, task_id, partial=False)
    def patch(self, request, task_id):
        return self._update(request, task_id, partial=True)
    def delete(self, request, task_id):
        task = get_object_or_404(scoped(request.user), pk=task_id)
        if not can_manage(request.user, task): return Response({'detail':'Permission denied.'}, status=403)
        task.delete()
        return Response(status=204)
    def _update(self, request, task_id, partial):
        task = get_object_or_404(scoped(request.user), pk=task_id)
        if not can_manage(request.user, task): return Response({'detail':'Permission denied.'}, status=403)
        data = request.data
        if not partial or 'title' in data:
            title = (data.get('title') or '').strip()
            if not title: return Response({'detail':'Title is required.'}, status=400)
            if task.title != title:
                _log(task, actor=request.user, action='title_changed', field_name='title', old_value=task.title, new_value=title)
                task.title = title
        for field in ['description','original_deadline_text']:
            if field in data:
                old = getattr(task, field)
                new = data.get(field) or ''
                if old != new:
                    _log(task, actor=request.user, action=f'{field}_changed', field_name=field, old_value=old, new_value=new)
                    setattr(task, field, new)
        if 'priority' in data:
            pr = data.get('priority')
            if pr not in Task.Priority.values: return Response({'detail':'Invalid priority.'}, status=400)
            if task.priority != pr:
                _log(task, actor=request.user, action='priority_changed', field_name='priority', old_value=task.priority, new_value=pr)
                task.priority = pr
        if 'due_date' in data:
            old = str(task.due_date or '')
            task.due_date = data.get('due_date') or None
            new = str(task.due_date or '')
            if old != new:
                _log(task, actor=request.user, action='due_date_changed', field_name='due_date', old_value=old, new_value=new)
        if 'status' in data:
            new_status = data.get('status')
            if new_status not in Task.Status.values: return Response({'detail':'Invalid status.'}, status=400)
            old = task.status
            if old != new_status:
                task.status = new_status
                if new_status == Task.Status.COMPLETED: task.completed_at = timezone.now()
                elif old == Task.Status.COMPLETED: task.completed_at = None
                _log(task, actor=request.user, action='status_changed', field_name='status', old_value=old, new_value=new_status)
        task.save()
        return Response(serialize_task(task))

class TaskStatusAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request, task_id):
        task = get_object_or_404(scoped(request.user), pk=task_id)
        if not can_manage(request.user, task): return Response({'detail':'Permission denied.'}, status=403)
        old = task.status
        new = request.data.get('status')
        if new not in Task.Status.values: return Response({'detail':'Invalid status.'}, status=400)
        task.status = new
        if new == Task.Status.COMPLETED: task.completed_at = timezone.now()
        elif old == Task.Status.COMPLETED: task.completed_at = None
        task.save(update_fields=['status','completed_at','updated_at'])
        _log(task, actor=request.user, action='status_changed', field_name='status', old_value=old, new_value=new)
        if new == Task.Status.COMPLETED and task.created_by:
            notify_user(recipient=task.created_by, organization=task.organization, actor=request.user, task=task, meeting=task.meeting, notification_type=Notification.Type.TASK_COMPLETED, title='Task completed', message=f'Task completed: {task.title}')
        return Response(serialize_task(task))

class TaskAssignAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request, task_id):
        task = get_object_or_404(scoped(request.user), pk=task_id)
        if not can_manage(request.user, task): return Response({'detail':'Permission denied.'}, status=403)
        user_id = request.data.get('assigned_to')
        if not user_id: return Response({'detail':'assigned_to is required.'}, status=400)
        assignee = get_object_or_404(User, pk=user_id)
        if not request.user.is_super_admin and assignee.organization_id != task.organization_id:
            return Response({'detail':'Assigned user must belong to the same organization.'}, status=400)
        old = str(task.assigned_to_id or '')
        task.assigned_to = assignee
        task.save(update_fields=['assigned_to','updated_at'])
        _log(task, actor=request.user, action='assigned', field_name='assigned_to', old_value=old, new_value=str(assignee.id))
        notify_user(recipient=assignee, organization=task.organization, actor=request.user, task=task, meeting=task.meeting, notification_type=Notification.Type.TASK_ASSIGNED, title='Task assigned to you', message=f'You were assigned task: {task.title}')
        return Response(serialize_task(task))

class TaskUnassignAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request, task_id):
        task = get_object_or_404(scoped(request.user), pk=task_id)
        if not can_manage(request.user, task): return Response({'detail':'Permission denied.'}, status=403)
        old = str(task.assigned_to_id or '')
        task.assigned_to = None
        task.save(update_fields=['assigned_to','updated_at'])
        _log(task, actor=request.user, action='unassigned', field_name='assigned_to', old_value=old, new_value='')
        return Response(serialize_task(task))

class TaskCommentsAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, task_id):
        task = get_object_or_404(scoped(request.user), pk=task_id)
        comments = task.comments.select_related('author').all()
        return Response([{'id':str(c.id),'author':c.author.username if c.author else None,'body':c.body,'is_blocker':c.is_blocker,'created_at':c.created_at} for c in comments])
    def post(self, request, task_id):
        task = get_object_or_404(scoped(request.user), pk=task_id)
        if not can_manage(request.user, task): return Response({'detail':'Permission denied.'}, status=403)
        body = (request.data.get('body') or '').strip()
        if not body: return Response({'detail':'Comment body is required.'}, status=400)
        comment = TaskComment.objects.create(task=task, author=request.user, body=body, is_blocker=bool(request.data.get('is_blocker')))
        _log(task, actor=request.user, action='comment_added', new_value=('blocker' if comment.is_blocker else 'comment'))
        if task.assigned_to_id:
            notify_user(recipient=task.assigned_to, organization=task.organization, actor=request.user, task=task, meeting=task.meeting, notification_type=Notification.Type.TASK_COMMENT, title='New task comment', message=f'A comment was added to: {task.title}')
        return Response({'id':str(comment.id),'body':comment.body,'is_blocker':comment.is_blocker}, status=201)

class TaskHistoryAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, task_id):
        task = get_object_or_404(scoped(request.user), pk=task_id)
        acts = task.activities.select_related('actor').all()[:200]
        return Response([{'id':str(a.id),'actor':a.actor.username if a.actor else None,'action':a.action,'field_name':a.field_name,'old_value':a.old_value,'new_value':a.new_value,'created_at':a.created_at} for a in acts])

class TaskDashboardStatsAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        qs = scoped(request.user)
        today = timezone.localdate()
        data = {
            'total': qs.count(),
            'pending': qs.filter(status=Task.Status.TODO).count(),
            'in_progress': qs.filter(status=Task.Status.IN_PROGRESS).count(),
            'in_review': qs.filter(status=Task.Status.IN_REVIEW).count(),
            'completed': qs.filter(status=Task.Status.COMPLETED).count(),
            'cancelled': qs.filter(status=Task.Status.CANCELLED).count(),
            'overdue': qs.filter(due_date__lt=today).exclude(status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED]).count(),
            'unassigned': qs.filter(assigned_to__isnull=True).count(),
            'without_due_date': qs.filter(due_date__isnull=True).count(),
        }
        return Response(data)

class ConvertActionItemAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request, action_item_id):
        ai = get_object_or_404(MeetingActionItem.objects.select_related('meeting','organization'), pk=action_item_id)
        if not request.user.is_super_admin and ai.organization_id != request.user.organization_id:
            return Response({'detail':'Not found.'}, status=404)
        if not (request.user.is_super_admin or getattr(request.user,'is_org_manager',False) or ai.meeting.created_by_id == request.user.id):
            return Response({'detail':'Permission denied.'}, status=403)
        try:
            task = convert_action_item_to_task(action_item=ai, actor=request.user)
            return Response({'id':str(task.id)}, status=201)
        except TaskConversionError as exc:
            return Response({'detail':str(exc)}, status=400)
