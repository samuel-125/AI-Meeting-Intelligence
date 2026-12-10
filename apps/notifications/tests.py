from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Organization
from apps.meetings.models import Meeting
from apps.tasks.models import Task
from apps.notifications.models import Notification
from apps.notifications.services import notify_user

User = get_user_model()


class NotificationTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name='Org A', slug='org-a')
        self.org_b = Organization.objects.create(name='Org B', slug='org-b')
        self.admin = User.objects.create_user(username='admin', email='a@a.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org)
        self.member = User.objects.create_user(username='member', email='m@a.com', password='StrongPass!234', role=User.Role.MEMBER, organization=self.org)
        self.outsider = User.objects.create_user(username='outsider', email='o@b.com', password='StrongPass!234', role=User.Role.MEMBER, organization=self.org_b)
        self.meeting = Meeting.objects.create(organization=self.org, title='Weekly', meeting_date=timezone.localdate(), start_time='10:00:00', created_by=self.admin)

    def test_notification_created_for_assignment(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse('tasks:task_create'), {
            'title': 'Notify task', 'description': '', 'assigned_to': self.member.id,
            'due_date': '', 'original_deadline_text': '', 'priority': 'medium', 'status': 'todo'
        })
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Notification.objects.filter(recipient=self.member, notification_type=Notification.Type.TASK_ASSIGNED, task__title='Notify task').exists())

    def test_cross_org_notification_blocked(self):
        n = notify_user(recipient=self.outsider, organization=self.org, title='x', message='x', notification_type=Notification.Type.SYSTEM)
        self.assertIsNone(n)
        self.assertFalse(Notification.objects.filter(recipient=self.outsider, title='x').exists())

    def test_notification_list_org_isolation_and_auth(self):
        n = Notification.objects.create(organization=self.org, recipient=self.member, title='Mine', message='m')
        Notification.objects.create(organization=self.org_b, recipient=self.outsider, title='Theirs', message='m')
        resp = self.client.get(reverse('notifications:list'))
        self.assertEqual(resp.status_code, 302)
        self.client.force_login(self.member)
        resp = self.client.get(reverse('notifications:list'))
        self.assertContains(resp, 'Mine')
        self.assertNotContains(resp, 'Theirs')

    def test_mark_read_and_mark_all_read(self):
        n1 = Notification.objects.create(organization=self.org, recipient=self.member, title='N1')
        n2 = Notification.objects.create(organization=self.org, recipient=self.member, title='N2')
        self.client.force_login(self.member)
        self.client.post(reverse('notifications:mark_read', args=[n1.pk]))
        n1.refresh_from_db()
        self.assertTrue(n1.is_read)
        self.assertIsNotNone(n1.read_at)
        self.client.post(reverse('notifications:mark_all_read'))
        n2.refresh_from_db()
        self.assertTrue(n2.is_read)

    def test_dedupe_prevents_duplicate(self):
        notify_user(recipient=self.member, organization=self.org, title='A', dedupe_key='k1')
        notify_user(recipient=self.member, organization=self.org, title='A2', dedupe_key='k1')
        self.assertEqual(Notification.objects.filter(recipient=self.member, dedupe_key='k1').count(), 1)

    def test_reminder_command_due_soon_overdue_and_exclusions(self):
        today = timezone.localdate()
        due_soon = Task.objects.create(organization=self.org, title='Soon', created_by=self.admin, assigned_to=self.member, due_date=today + timedelta(days=1), status=Task.Status.TODO)
        overdue = Task.objects.create(organization=self.org, title='Late', created_by=self.admin, assigned_to=self.member, due_date=today - timedelta(days=1), status=Task.Status.TODO)
        Task.objects.create(organization=self.org, title='No deadline', created_by=self.admin, assigned_to=self.member, due_date=None, status=Task.Status.TODO)
        Task.objects.create(organization=self.org, title='Done', created_by=self.admin, assigned_to=self.member, due_date=today - timedelta(days=1), status=Task.Status.COMPLETED)
        Task.objects.create(organization=self.org, title='Cancelled', created_by=self.admin, assigned_to=self.member, due_date=today - timedelta(days=1), status=Task.Status.CANCELLED)

        call_command('process_notifications', '--once')
        self.assertTrue(Notification.objects.filter(recipient=self.member, task=due_soon, notification_type=Notification.Type.TASK_DUE_SOON).exists())
        self.assertTrue(Notification.objects.filter(recipient=self.member, task=overdue, notification_type=Notification.Type.TASK_OVERDUE).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.member, task__title='No deadline').exists())
        self.assertFalse(Notification.objects.filter(recipient=self.member, task__title='Done', notification_type=Notification.Type.TASK_OVERDUE).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.member, task__title='Cancelled', notification_type=Notification.Type.TASK_OVERDUE).exists())

        # idempotent
        count_before = Notification.objects.count()
        call_command('process_notifications', '--once')
        self.assertEqual(Notification.objects.count(), count_before)

    def test_preferences_disable_task_notifications(self):
        self.member.notify_task_updates = False
        self.member.save(update_fields=['notify_task_updates'])
        n = notify_user(recipient=self.member, organization=self.org, title='x', notification_type=Notification.Type.TASK_ASSIGNED)
        self.assertIsNone(n)

    def test_notification_page_contains_websocket_endpoint(self):
        self.client.force_login(self.member)
        resp = self.client.get(reverse('notifications:list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "/ws/notifications/")
        self.assertContains(resp, "window.location.protocol === 'https:' ? 'wss' : 'ws'")
