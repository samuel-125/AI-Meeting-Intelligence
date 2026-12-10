from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.analysis.models import MeetingActionItem
from .models import Task, TaskActivity


class TaskConversionError(ValueError):
    pass


def _log(task: Task, *, actor=None, action: str, field_name: str = '', old_value: str = '', new_value: str = ''):
    TaskActivity.objects.create(task=task, actor=actor, action=action, field_name=field_name, old_value=str(old_value or ''), new_value=str(new_value or ''))


def convert_action_item_to_task(*, action_item: MeetingActionItem, actor, assigned_to=None) -> Task:
    if action_item.review_status != MeetingActionItem.ReviewStatus.APPROVED:
        raise TaskConversionError('Only approved action items can be converted into tasks.')
    if hasattr(action_item, 'operational_task') and action_item.operational_task_id:
        raise TaskConversionError('This action item has already been converted to a task.')
    if assigned_to and assigned_to.organization_id != action_item.organization_id:
        raise TaskConversionError('Assigned user must belong to the same organization.')

    with transaction.atomic():
        locked = MeetingActionItem.objects.select_for_update().get(pk=action_item.pk)
        if locked.review_status != MeetingActionItem.ReviewStatus.APPROVED:
            raise TaskConversionError('Only approved action items can be converted into tasks.')
        if hasattr(locked, 'operational_task') and Task.objects.filter(source_action_item=locked).exists():
            raise TaskConversionError('This action item has already been converted to a task.')

        task = Task.objects.create(
            organization=locked.organization,
            meeting=locked.meeting,
            source_action_item=locked,
            title=locked.title,
            description=locked.description,
            assigned_to=assigned_to,
            created_by=actor,
            due_date=locked.due_date,
            original_deadline_text=locked.due_date_text,
            priority=locked.priority if locked.priority in Task.Priority.values else Task.Priority.UNSPECIFIED,
            status=Task.Status.TODO,
        )
        _log(task, actor=actor, action='created_from_action_item', new_value=str(locked.id))
        if assigned_to:
            _log(task, actor=actor, action='assigned', field_name='assigned_to', new_value=str(assigned_to.id))
    return task
