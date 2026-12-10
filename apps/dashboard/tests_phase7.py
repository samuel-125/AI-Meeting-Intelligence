from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Organization
from apps.meetings.models import Meeting
from apps.tasks.models import Task
from apps.analysis.models import MeetingAnalysis, MeetingDecision
from apps.transcripts.models import TranscriptionJob, Transcript
from apps.meetings.models import MeetingFile
from django.core.files.uploadedfile import SimpleUploadedFile

User = get_user_model()


class DashboardAnalyticsTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name='Org A', slug='org-a')
        self.org_b = Organization.objects.create(name='Org B', slug='org-b')
        self.admin = User.objects.create_user(username='admin', email='a@a.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org)
        self.member = User.objects.create_user(username='member', email='m@a.com', password='StrongPass!234', role=User.Role.MEMBER, organization=self.org)
        self.other = User.objects.create_user(username='other', email='o@b.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org_b)

        self.meeting = Meeting.objects.create(organization=self.org, title='M1', meeting_date=timezone.localdate(), start_time='10:00:00', created_by=self.admin, status=Meeting.Status.COMPLETED)
        Meeting.objects.create(organization=self.org_b, title='M2', meeting_date=timezone.localdate(), start_time='10:00:00', created_by=self.other)
        Task.objects.create(organization=self.org, title='T1', created_by=self.admin, assigned_to=self.member, status=Task.Status.TODO, due_date='2000-01-01')
        Task.objects.create(organization=self.org, title='T2', created_by=self.admin, status=Task.Status.COMPLETED)
        Task.objects.create(organization=self.org_b, title='T-other', created_by=self.other)

        audio = MeetingFile.objects.create(meeting=self.meeting, organization=self.org, uploaded_by=self.admin, file=SimpleUploadedFile('a.mp3', b'ID3'+b'0'*10, content_type='audio/mpeg'), original_name='a.mp3', file_type=MeetingFile.FileType.AUDIO, content_type='audio/mpeg', size_bytes=13)
        job = TranscriptionJob.objects.create(organization=self.org, meeting=self.meeting, audio_file=audio, requested_by=self.admin, status=TranscriptionJob.Status.COMPLETED)
        transcript = Transcript.objects.create(job=job, organization=self.org, meeting=self.meeting, audio_file=audio, full_text='x', original_full_text='x')
        analysis = MeetingAnalysis.objects.create(organization=self.org, meeting=self.meeting, transcript=transcript, status=MeetingAnalysis.Status.COMPLETED)
        MeetingDecision.objects.create(analysis=analysis, organization=self.org, meeting=self.meeting, transcript=transcript, title='D1', review_status=MeetingDecision.ReviewStatus.APPROVED)

    def test_dashboard_stats_org_scoped_for_manager(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('dashboard:index'))
        self.assertEqual(resp.status_code, 200)
        # stats include org data only, not other org's
        self.assertEqual(resp.context['stats']['total_tasks'], 2)
        self.assertEqual(resp.context['stats']['total_meetings'], 1)
        self.assertEqual(resp.context['stats']['confirmed_decisions'], 1)
        self.assertEqual(resp.context['stats']['successful_transcriptions'], 1)
        self.assertContains(resp, 'Org A')
        self.assertNotContains(resp, 'Org B')

    def test_dashboard_member_sees_own_task_scope(self):
        self.client.force_login(self.member)
        resp = self.client.get(reverse('dashboard:index'))
        self.assertEqual(resp.status_code, 200)
        # member sees assigned tasks only
        self.assertEqual(resp.context['stats']['total_tasks'], 1)
        self.assertEqual(resp.context['stats']['my_tasks_total'], 1)

    def test_dashboard_date_filter_applies(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('dashboard:index'), {'range': 'today'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['preset'], 'today')

    def test_dashboard_requires_auth(self):
        resp = self.client.get(reverse('dashboard:index'))
        self.assertEqual(resp.status_code, 302)

    def test_dashboard_renders_chart_containers_and_chart_payload(self):
        import json

        self.client.force_login(self.admin)
        resp = self.client.get(reverse('dashboard:index'))
        self.assertEqual(resp.status_code, 200)
        for canvas_id in [
            'meetingsOverTime',
            'completedPending',
            'tasksByStatus',
            'tasksByPriority',
            'decisionsChart',
            'transcriptionChart',
            'overdueChart',
        ]:
            self.assertContains(resp, f'id="{canvas_id}"')
        # Regression: chart script must be rendered (base block is extra_scripts).
        self.assertContains(resp, 'chart.umd.min.js')
        self.assertContains(resp, 'window.__dashboardCharts')

        charts = json.loads(resp.context['charts_json'])
        for key in [
            'meetings_over_time',
            'tasks_by_status',
            'tasks_by_priority',
            'completed_vs_pending',
            'overdue_over_time',
            'decisions_by_review_status',
            'transcription_status',
        ]:
            self.assertIn(key, charts)
            self.assertIn('labels', charts[key])
            self.assertIn('values', charts[key])
            self.assertIsInstance(charts[key]['labels'], list)
            self.assertIsInstance(charts[key]['values'], list)
            self.assertEqual(len(charts[key]['labels']), len(charts[key]['values']))

    def test_dashboard_chart_payload_is_org_scoped_for_member(self):
        import json

        self.client.force_login(self.member)
        resp = self.client.get(reverse('dashboard:index'))
        self.assertEqual(resp.status_code, 200)
        charts = json.loads(resp.context['charts_json'])
        # Member-visible meetings are only org meetings they created/participate in.
        # Org A has M1 (created by admin, member not participant) so member sees 0 meetings.
        self.assertEqual(resp.context['stats']['total_meetings'], 0)
        self.assertEqual(sum(charts['meetings_over_time']['values']), 0)
        # Task charts/stats are scoped to member's assigned tasks only.
        self.assertEqual(resp.context['stats']['total_tasks'], 1)
        self.assertEqual(sum(charts['tasks_by_status']['values']), 1)

    def test_dashboard_charts_handle_empty_dataset_without_error(self):
        import json

        empty_org = Organization.objects.create(name='Empty Org', slug='empty-org')
        user = User.objects.create_user(
            username='emptyadmin', email='empty@a.com', password='StrongPass!234',
            role=User.Role.ORGANIZATION_ADMIN, organization=empty_org,
        )
        self.client.force_login(user)
        resp = self.client.get(reverse('dashboard:index'))
        self.assertEqual(resp.status_code, 200)
        charts = json.loads(resp.context['charts_json'])
        self.assertEqual(charts['meetings_over_time']['values'], [])
        self.assertEqual(charts['overdue_over_time']['values'], [])
        self.assertEqual(sum(charts['tasks_by_status']['values']), 0)
        self.assertEqual(sum(charts['decisions_by_review_status']['values']), 0)
        self.assertEqual(sum(charts['transcription_status']['values']), 0)
