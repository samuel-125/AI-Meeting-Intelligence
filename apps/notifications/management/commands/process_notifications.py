from __future__ import annotations

import time
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.notifications.models import Notification
from apps.notifications.services import notify_user
from apps.tasks.models import Task
from apps.meetings.models import Meeting


class Command(BaseCommand):
    help = 'Process due-soon/overdue task reminders and upcoming meeting reminders.'

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true')
        parser.add_argument('--loop', action='store_true')
        parser.add_argument('--interval', type=int, default=300)

    def handle(self, *args, **options):
        once = options['once']
        loop = options['loop']
        interval = max(30, options['interval'])
        if not once and not loop:
            once = True
        while True:
            created = self._run_once()
            self.stdout.write(self.style.SUCCESS(f'Notifications created: {created}'))
            if once and not loop:
                break
            if not loop:
                break
            time.sleep(interval)

    def _run_once(self):
        today = timezone.localdate()
        soon = today + timedelta(days=2)
        created = 0

        # due soon
        due_soon_tasks = Task.objects.select_related('assigned_to','organization','meeting').filter(
            due_date__isnull=False, due_date__gte=today, due_date__lte=soon,
        ).exclude(status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED])
        for task in due_soon_tasks:
            if not task.assigned_to_id:
                continue
            if not getattr(task.assigned_to, 'notify_reminders', True):
                continue
            n = notify_user(
                recipient=task.assigned_to,
                organization=task.organization,
                task=task,
                meeting=task.meeting,
                notification_type=Notification.Type.TASK_DUE_SOON,
                title='Task due soon',
                message=f'Task "{task.title}" is due on {task.due_date}.',
                dedupe_key=f'task_due_soon:{task.id}:{task.due_date}',
            )
            if n: created += 1

        # overdue
        overdue_tasks = Task.objects.select_related('assigned_to','organization','meeting').filter(
            due_date__isnull=False, due_date__lt=today,
        ).exclude(status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED])
        for task in overdue_tasks:
            if not task.assigned_to_id:
                continue
            if not getattr(task.assigned_to, 'notify_reminders', True):
                continue
            n = notify_user(
                recipient=task.assigned_to,
                organization=task.organization,
                task=task,
                meeting=task.meeting,
                notification_type=Notification.Type.TASK_OVERDUE,
                title='Task overdue',
                message=f'Task "{task.title}" was due on {task.due_date}.',
                dedupe_key=f'task_overdue:{task.id}:{today.isoformat()}',
            )
            if n: created += 1

        # upcoming meetings (next 24h) - simple reminder
        now = timezone.now()
        upcoming = Meeting.objects.select_related('organization','created_by').filter(
            meeting_date__gte=today, meeting_date__lte=(today + timedelta(days=1))
        ).exclude(status=Meeting.Status.CANCELLED)
        for meeting in upcoming:
            for member in meeting.organization.users.filter(is_active=True)[:200]:
                if not getattr(member, 'notify_meeting_updates', True):
                    continue
                n = notify_user(
                    recipient=member,
                    organization=meeting.organization,
                    meeting=meeting,
                    notification_type=Notification.Type.MEETING_REMINDER,
                    title='Upcoming meeting reminder',
                    message=f'Meeting "{meeting.title}" is scheduled for {meeting.meeting_date} {meeting.start_time}.',
                    dedupe_key=f'meeting_reminder:{meeting.id}:{member.id}:{meeting.meeting_date}',
                )
                if n: created += 1
        return created
