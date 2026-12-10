from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Organization
from apps.meetings.models import Meeting

User = get_user_model()

class ReportTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name='Org A', slug='org-a')
        self.org_b = Organization.objects.create(name='Org B', slug='org-b')
        self.admin = User.objects.create_user(username='admin', email='a@a.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org)
        self.other = User.objects.create_user(username='other', email='o@b.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org_b)
        self.meeting = Meeting.objects.create(organization=self.org, title='Weekly', meeting_date='2026-12-05', start_time='10:00:00', created_by=self.admin)

    def test_pdf_download(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse('reports:meeting_pdf', args=[self.meeting.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertTrue(r.content.startswith(b'%PDF'))

    def test_docx_download(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse('reports:meeting_docx', args=[self.meeting.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertIn('wordprocessingml', r['Content-Type'])
        self.assertTrue(len(r.content) > 100)

    def test_org_isolation(self):
        self.client.force_login(self.other)
        r = self.client.get(reverse('reports:meeting_pdf', args=[self.meeting.pk]))
        self.assertEqual(r.status_code, 404)

    def test_requires_auth(self):
        r = self.client.get(reverse('reports:meeting_pdf', args=[self.meeting.pk]))
        self.assertEqual(r.status_code, 302)
