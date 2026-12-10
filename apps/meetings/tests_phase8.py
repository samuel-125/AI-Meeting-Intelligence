from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Organization
from apps.meetings.models import Meeting

User = get_user_model()


class MeetingCalendarTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name='Org A', slug='org-a')
        self.org_b = Organization.objects.create(name='Org B', slug='org-b')
        self.admin = User.objects.create_user(username='admin', email='a@a.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org)
        self.other = User.objects.create_user(username='other', email='o@b.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org_b)
        self.meeting = Meeting.objects.create(organization=self.org, title='OrgA Meeting', meeting_date=timezone.localdate(), start_time='10:00:00', created_by=self.admin)
        Meeting.objects.create(organization=self.org_b, title='OrgB Meeting', meeting_date=timezone.localdate(), start_time='11:00:00', created_by=self.other)

    def test_calendar_requires_auth(self):
        resp = self.client.get(reverse('meetings:meeting_calendar'))
        self.assertEqual(resp.status_code, 302)

    def test_calendar_org_scoped(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('meetings:meeting_calendar'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'OrgA Meeting')
        self.assertNotContains(resp, 'OrgB Meeting')

    def test_calendar_views_and_filters(self):
        self.client.force_login(self.admin)
        for view in ['month', 'week', 'day']:
            resp = self.client.get(reverse('meetings:meeting_calendar'), {'view': view, 'date': timezone.localdate().isoformat()})
            self.assertEqual(resp.status_code, 200)
        resp = self.client.get(reverse('meetings:meeting_calendar'), {'status': 'scheduled'})
        self.assertContains(resp, 'OrgA Meeting')
