from __future__ import annotations

import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Organization
from apps.meetings.models import Meeting
from apps.tasks.models import Task

User = get_user_model()


class TaskApiPhase7Tests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name='Org A', slug='org-a')
        self.org_b = Organization.objects.create(name='Org B', slug='org-b')
        self.admin = User.objects.create_user(username='admin', email='a@a.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org)
        self.member = User.objects.create_user(username='member', email='m@a.com', password='StrongPass!234', role=User.Role.MEMBER, organization=self.org)
        self.other = User.objects.create_user(username='other', email='o@b.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org_b)
        self.meeting = Meeting.objects.create(organization=self.org, title='Weekly', meeting_date=timezone.localdate(), start_time='10:00:00', created_by=self.admin)
        self.task = Task.objects.create(organization=self.org, meeting=self.meeting, title='Task 1', created_by=self.admin, assigned_to=self.member, status=Task.Status.TODO)

    def test_task_list_create_api(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse('tasks:api_tasks'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['count'], 1)
        r2 = self.client.post(reverse('tasks:api_tasks'), data={'title':'API Task','description':'d','assigned_to':str(self.member.id),'priority':'high','status':'todo'})
        self.assertEqual(r2.status_code, 201)
        self.assertTrue(Task.objects.filter(title='API Task', organization=self.org).exists())

    def test_task_detail_update_delete_api(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse('tasks:api_task_detail', args=[self.task.pk]))
        self.assertEqual(r.status_code, 200)
        r2 = self.client.patch(reverse('tasks:api_task_detail', args=[self.task.pk]), data=json.dumps({'title':'Updated','status':'in_progress'}), content_type='application/json')
        self.assertEqual(r2.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.title, 'Updated')
        self.assertEqual(self.task.status, Task.Status.IN_PROGRESS)
        r3 = self.client.delete(reverse('tasks:api_task_detail', args=[self.task.pk]))
        self.assertEqual(r3.status_code, 204)
        self.assertFalse(Task.objects.filter(pk=self.task.pk).exists())

    def test_assign_unassign_api_validates_org(self):
        self.client.force_login(self.admin)
        # cannot assign user from other org
        r = self.client.post(reverse('tasks:api_task_assign', args=[self.task.pk]), data=json.dumps({'assigned_to': str(self.other.id)}), content_type='application/json')
        self.assertEqual(r.status_code, 400)
        # assign valid
        r2 = self.client.post(reverse('tasks:api_task_assign', args=[self.task.pk]), data=json.dumps({'assigned_to': str(self.member.id)}), content_type='application/json')
        self.assertEqual(r2.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.assigned_to_id, self.member.id)
        # unassign
        r3 = self.client.post(reverse('tasks:api_task_unassign', args=[self.task.pk]))
        self.assertEqual(r3.status_code, 200)
        self.task.refresh_from_db()
        self.assertIsNone(self.task.assigned_to_id)

    def test_status_comments_history_dashboard_stats_api(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse('tasks:api_task_status', args=[self.task.pk]), data=json.dumps({'status':'completed'}), content_type='application/json')
        self.assertEqual(r.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, 'completed')
        self.assertIsNotNone(self.task.completed_at)

        r2 = self.client.post(reverse('tasks:api_task_comments', args=[self.task.pk]), data=json.dumps({'body':'Done now','is_blocker':False}), content_type='application/json')
        self.assertEqual(r2.status_code, 201)
        r3 = self.client.get(reverse('tasks:api_task_comments', args=[self.task.pk]))
        self.assertEqual(r3.status_code, 200)
        self.assertEqual(len(r3.json()), 1)

        r4 = self.client.get(reverse('tasks:api_task_history', args=[self.task.pk]))
        self.assertEqual(r4.status_code, 200)
        self.assertTrue(len(r4.json()) >= 1)

        r5 = self.client.get(reverse('tasks:api_dashboard_stats'))
        self.assertEqual(r5.status_code, 200)
        self.assertIn('total', r5.json())
        self.assertIn('overdue', r5.json())

    def test_api_org_isolation_and_auth(self):
        # unauth
        r = self.client.get(reverse('tasks:api_tasks'))
        self.assertEqual(r.status_code, 403)
        # other org cannot access
        self.client.force_login(self.other)
        r2 = self.client.get(reverse('tasks:api_task_detail', args=[self.task.pk]))
        self.assertEqual(r2.status_code, 404)
