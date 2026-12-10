from __future__ import annotations

from datetime import timedelta
import json

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.shortcuts import render
from django.utils import timezone

from apps.accounts.models import Organization
from apps.meetings.models import Meeting
from apps.transcripts.models import TranscriptionJob
from apps.analysis.models import MeetingAnalysis, MeetingDecision
from apps.tasks.models import Task


def _date_range(request):
    preset = (request.GET.get('range') or '30').strip()
    today = timezone.localdate()
    start = end = None
    label = 'Last 30 days'
    if preset == 'today':
        start = end = today
        label = 'Today'
    elif preset == '7':
        start = today - timedelta(days=6)
        end = today
        label = 'Last 7 days'
    elif preset == '30':
        start = today - timedelta(days=29)
        end = today
        label = 'Last 30 days'
    elif preset == '90':
        start = today - timedelta(days=89)
        end = today
        label = 'Last 90 days'
    elif preset == 'custom':
        try:
            start = timezone.datetime.fromisoformat(request.GET.get('start') or '').date()
            end = timezone.datetime.fromisoformat(request.GET.get('end') or '').date()
            if start > end:
                start, end = end, start
            label = 'Custom range'
        except Exception:
            start = today - timedelta(days=29)
            end = today
            preset = '30'
            label = 'Last 30 days'
    else:
        preset = '30'
        start = today - timedelta(days=29)
        end = today
    return preset, start, end, label


@login_required
def index(request):
    user = request.user
    organization = user.organization
    preset, start, end, range_label = _date_range(request)
    is_manager = bool(user.is_super_admin or (organization and user.can_manage_organization(organization)) or getattr(user, 'role', '') == 'manager')

    ctx = {
        'organization': organization,
        'members_count': organization.users.count() if organization else 0,
        'can_manage_org': organization is not None and user.can_manage_organization(organization),
        'can_create_org': user.is_super_admin or user.organization_id is None,
        'preset': preset,
        'start': start.isoformat() if start else '',
        'end': end.isoformat() if end else '',
        'range_label': range_label,
        'is_manager_dashboard': is_manager,
    }

    if not organization and not user.is_super_admin:
        ctx.update({'stats': {}, 'charts_json': '{}'})
        return render(request, 'dashboard/index.html', ctx)

    meeting_qs = Meeting.objects.all() if user.is_super_admin and not organization else Meeting.objects.filter(organization=organization)
    task_qs = Task.objects.select_related('assigned_to').all() if user.is_super_admin and not organization else Task.objects.filter(organization=organization)
    transcript_qs = TranscriptionJob.objects.filter(meeting__organization=organization) if organization else TranscriptionJob.objects.all()
    analysis_qs = MeetingAnalysis.objects.filter(organization=organization) if organization else MeetingAnalysis.objects.all()
    decision_qs = MeetingDecision.objects.filter(organization=organization) if organization else MeetingDecision.objects.all()

    # member scoping
    my_task_qs = task_qs.filter(assigned_to=user)
    visible_task_qs = task_qs if is_manager else my_task_qs
    if is_manager:
        visible_meeting_qs = meeting_qs
    else:
        q = Q(created_by=user)
        if user.email:
            q |= Q(participants__email__iexact=user.email)
        visible_meeting_qs = meeting_qs.filter(q).distinct()

    # time-filtered querysets for "over time" charts
    def in_range_dt(qs, field):
        if start and end:
            # inclusive date range on date/datetime
            lookup = {f"{field}__date__gte": start, f"{field}__date__lte": end} if field.endswith('_at') or field == 'created_at' or field == 'updated_at' else {f"{field}__gte": start, f"{field}__lte": end}
            return qs.filter(**lookup)
        return qs

    meetings_in_range = meeting_qs.filter(meeting_date__gte=start, meeting_date__lte=end) if start and end else meeting_qs
    tasks_in_range = task_qs.filter(created_at__date__gte=start, created_at__date__lte=end) if start and end else task_qs
    visible_meetings_in_range = visible_meeting_qs.filter(meeting_date__gte=start, meeting_date__lte=end) if start and end else visible_meeting_qs

    today = timezone.localdate()
    stats = {
        'total_meetings': visible_meeting_qs.count(),
        'meetings_completed': visible_meeting_qs.filter(status=Meeting.Status.COMPLETED).count(),
        'meetings_upcoming': visible_meeting_qs.filter(meeting_date__gte=today).exclude(status=Meeting.Status.CANCELLED).count(),
        'total_transcription_jobs': transcript_qs.count() if is_manager else transcript_qs.filter(meeting__in=visible_meeting_qs).count(),
        'successful_transcriptions': (transcript_qs if is_manager else transcript_qs.filter(meeting__in=visible_meeting_qs)).filter(status=TranscriptionJob.Status.COMPLETED).count(),
        'failed_transcriptions': (transcript_qs if is_manager else transcript_qs.filter(meeting__in=visible_meeting_qs)).filter(status=TranscriptionJob.Status.FAILED).count(),
        'total_ai_analyses': (analysis_qs if is_manager else analysis_qs.filter(meeting__in=visible_meeting_qs)).count(),
        'decisions_awaiting_review': (decision_qs if is_manager else decision_qs.filter(meeting__in=visible_meeting_qs)).filter(review_status=MeetingDecision.ReviewStatus.PENDING_REVIEW).count(),
        'confirmed_decisions': (decision_qs if is_manager else decision_qs.filter(meeting__in=visible_meeting_qs)).filter(review_status=MeetingDecision.ReviewStatus.APPROVED).count(),
        'proposed_decisions': (decision_qs if is_manager else decision_qs.filter(meeting__in=visible_meeting_qs)).filter(review_status=MeetingDecision.ReviewStatus.PENDING_REVIEW).count(),
        'total_tasks': visible_task_qs.count(),
        'tasks_completed': visible_task_qs.filter(status=Task.Status.COMPLETED).count(),
        'tasks_in_progress': visible_task_qs.filter(status=Task.Status.IN_PROGRESS).count(),
        'tasks_overdue': visible_task_qs.filter(due_date__lt=today).exclude(status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED]).count(),
        'tasks_unassigned': task_qs.filter(assigned_to__isnull=True).count() if is_manager else my_task_qs.filter(assigned_to__isnull=True).count(),
        'my_tasks_total': my_task_qs.count(),
        'my_tasks_overdue': my_task_qs.filter(due_date__lt=today).exclude(status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED]).count(),
    }

    # Charts
    meetings_over_time = (
        visible_meetings_in_range.values('meeting_date').annotate(count=Count('id')).order_by('meeting_date')
    )
    mot_labels = [m['meeting_date'].isoformat() for m in meetings_over_time if m['meeting_date']]
    mot_values = [m['count'] for m in meetings_over_time if m['meeting_date']]

    task_status_rows = visible_task_qs.values('status').annotate(count=Count('id'))
    status_map = {r['status']: r['count'] for r in task_status_rows}
    status_labels = [label for _, label in Task.Status.choices]
    status_values = [status_map.get(key, 0) for key, _ in Task.Status.choices]

    task_priority_rows = visible_task_qs.values('priority').annotate(count=Count('id'))
    prio_map = {r['priority']: r['count'] for r in task_priority_rows}
    prio_labels = [label for _, label in Task.Priority.choices]
    prio_values = [prio_map.get(key, 0) for key, _ in Task.Priority.choices]

    completed_vs_pending = {
        'labels': ['Completed', 'Pending'],
        'values': [stats['tasks_completed'], max(stats['total_tasks'] - stats['tasks_completed'], 0)],
    }

    # overdue tasks over time (by due_date in range that are overdue now? show overdue counts by due date)
    overdue_rows = (
        visible_task_qs.filter(due_date__isnull=False, due_date__gte=start, due_date__lte=end)
        .exclude(status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED])
        .filter(due_date__lt=today)
        .values('due_date').annotate(count=Count('id')).order_by('due_date')
    )
    overdue_labels = [r['due_date'].isoformat() for r in overdue_rows]
    overdue_values = [r['count'] for r in overdue_rows]

    decision_rows = (decision_qs if is_manager else decision_qs.filter(meeting__in=visible_meeting_qs)).values('review_status').annotate(count=Count('id'))
    dec_map = {r['review_status']: r['count'] for r in decision_rows}
    dec_labels = [label for _, label in MeetingDecision.ReviewStatus.choices]
    dec_values = [dec_map.get(key, 0) for key, _ in MeetingDecision.ReviewStatus.choices]

    tx_rows = (transcript_qs if is_manager else transcript_qs.filter(meeting__in=visible_meeting_qs)).values('status').annotate(count=Count('id'))
    tx_map = {r['status']: r['count'] for r in tx_rows}
    tx_labels = [label for _, label in TranscriptionJob.Status.choices]
    tx_values = [tx_map.get(key, 0) for key, _ in TranscriptionJob.Status.choices]

    charts = {
        'meetings_over_time': {'labels': mot_labels, 'values': mot_values},
        'tasks_by_status': {'labels': status_labels, 'values': status_values},
        'tasks_by_priority': {'labels': prio_labels, 'values': prio_values},
        'completed_vs_pending': completed_vs_pending,
        'overdue_over_time': {'labels': overdue_labels, 'values': overdue_values},
        'decisions_by_review_status': {'labels': dec_labels, 'values': dec_values},
        'transcription_status': {'labels': tx_labels, 'values': tx_values},
    }

    ctx['stats'] = stats
    ctx['charts_json'] = json.dumps(charts)
    return render(request, 'dashboard/index.html', ctx)
