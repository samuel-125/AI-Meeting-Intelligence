from __future__ import annotations

import shutil, tempfile
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Organization
from apps.analysis.models import MeetingActionItem, MeetingAnalysis
from apps.meetings.models import Meeting
from apps.transcripts.models import Transcript, TranscriptionJob
from apps.tasks.models import Task, TaskActivity
from apps.tasks.services import TaskConversionError, convert_action_item_to_task

User = get_user_model()

class TaskBase(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name='Org A', slug='org-a')
        self.org_b = Organization.objects.create(name='Org B', slug='org-b')
        self.admin = User.objects.create_user(username='admin', email='a@a.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org)
        self.member = User.objects.create_user(username='member', email='m@a.com', password='StrongPass!234', role=User.Role.MEMBER, organization=self.org)
        self.other = User.objects.create_user(username='other', email='o@b.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org_b)
        self.meeting = Meeting.objects.create(organization=self.org, title='Weekly', meeting_date='2026-12-05', start_time='10:00:00', created_by=self.admin)
        # minimal transcript/analysis/action item
        from apps.meetings.models import MeetingFile
        from django.core.files.uploadedfile import SimpleUploadedFile
        audio = MeetingFile.objects.create(meeting=self.meeting, organization=self.org, uploaded_by=self.admin, file=SimpleUploadedFile('a.mp3', b'ID3'+b'0'*10, content_type='audio/mpeg'), original_name='a.mp3', file_type=MeetingFile.FileType.AUDIO, content_type='audio/mpeg', size_bytes=13)
        tjob = TranscriptionJob.objects.create(organization=self.org, meeting=self.meeting, audio_file=audio, requested_by=self.admin, status=TranscriptionJob.Status.COMPLETED)
        transcript = Transcript.objects.create(job=tjob, organization=self.org, meeting=self.meeting, audio_file=audio, full_text='x', original_full_text='x')
        self.analysis = MeetingAnalysis.objects.create(organization=self.org, meeting=self.meeting, transcript=transcript, status=MeetingAnalysis.Status.COMPLETED)
        self.action_item = MeetingActionItem.objects.create(analysis=self.analysis, organization=self.org, meeting=self.meeting, transcript=transcript, title='Prepare report', description='Do it', owner_name='John', priority='high', status='pending_review', review_status='approved')

class TaskConversionTests(TaskBase):
    def test_convert_approved_action_item(self):
        task = convert_action_item_to_task(action_item=self.action_item, actor=self.admin)
        self.assertEqual(task.title, 'Prepare report')
        self.assertEqual(task.source_action_item_id, self.action_item.id)
        self.assertEqual(task.status, Task.Status.TODO)
        self.assertTrue(TaskActivity.objects.filter(task=task, action='created_from_action_item').exists())

    def test_reject_unapproved_conversion(self):
        self.action_item.review_status = 'pending_review'
        self.action_item.save()
        with self.assertRaises(TaskConversionError):
            convert_action_item_to_task(action_item=self.action_item, actor=self.admin)

    def test_prevent_duplicate_conversion(self):
        convert_action_item_to_task(action_item=self.action_item, actor=self.admin)
        with self.assertRaises(TaskConversionError):
            convert_action_item_to_task(action_item=self.action_item, actor=self.admin)

class TaskWorkflowTests(TaskBase):
    def test_task_create_status_completion_and_reopen(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse('tasks:task_create'), {'title':'T1','description':'d','assigned_to':self.member.id,'due_date':'2026-12-20','original_deadline_text':'next week','priority':'high','status':'todo'})
        self.assertEqual(r.status_code, 302)
        task = Task.objects.get(title='T1')
        self.assertEqual(task.assigned_to_id, self.member.id)
        # complete
        r2 = self.client.post(reverse('tasks:task_quick_status', args=[task.pk]), {'status':'completed'})
        task.refresh_from_db()
        self.assertEqual(task.status, 'completed')
        self.assertIsNotNone(task.completed_at)
        # reopen
        self.client.post(reverse('tasks:task_quick_status', args=[task.pk]), {'status':'in_progress'})
        task.refresh_from_db()
        self.assertEqual(task.status, 'in_progress')
        self.assertIsNone(task.completed_at)

    def test_comment_and_audit_history(self):
        task = Task.objects.create(organization=self.org, meeting=self.meeting, title='T2', created_by=self.admin)
        self.client.force_login(self.admin)
        self.client.post(reverse('tasks:task_add_comment', args=[task.pk]), {'body':'Blocked by vendor', 'is_blocker':'on'})
        task.refresh_from_db()
        self.assertEqual(task.comments.count(), 1)
        self.assertTrue(task.comments.first().is_blocker)
        self.assertTrue(TaskActivity.objects.filter(task=task, action='comment_added').exists())

    def test_org_isolation(self):
        task = Task.objects.create(organization=self.org, meeting=self.meeting, title='Secret', created_by=self.admin)
        self.client.force_login(self.other)
        r = self.client.get(reverse('tasks:task_detail', args=[task.pk]))
        self.assertEqual(r.status_code, 404)

    def test_overdue_filter(self):
        Task.objects.create(organization=self.org, title='Overdue', created_by=self.admin, due_date='2000-01-01', status='todo')
        Task.objects.create(organization=self.org, title='Future', created_by=self.admin, due_date='2099-01-01', status='todo')
        self.client.force_login(self.admin)
        r = self.client.get(reverse('tasks:dashboard'), {'due':'overdue'})
        self.assertContains(r, 'Overdue')
        self.assertNotContains(r, 'Future')

    def test_api_convert_approved_action_item(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse('tasks:api_convert_action_item', args=[self.action_item.pk]))
        self.assertEqual(r.status_code, 201)
        self.assertTrue(Task.objects.filter(source_action_item=self.action_item).exists())
