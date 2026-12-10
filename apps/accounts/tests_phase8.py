from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Organization, OrganizationInvitation, MembershipAuditLog

User = get_user_model()


class OrgManagementPhase8Tests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name='Org A', slug='org-a')
        self.admin = User.objects.create_user(username='admin', email='admin@a.com', password='StrongPass!234', role=User.Role.ORGANIZATION_ADMIN, organization=self.org)
        self.member = User.objects.create_user(username='member', email='member@a.com', password='StrongPass!234', role=User.Role.MEMBER, organization=self.org)
        self.outsider = User.objects.create_user(username='outsider', email='outsider@b.com', password='StrongPass!234', role=User.Role.MEMBER)

    def test_admin_can_update_member_role_and_audit(self):
        self.client.force_login(self.admin)
        resp = self.client.post(reverse('accounts:organization_update_member_role', args=[self.org.pk, self.member.pk]), {'role': 'manager'})
        self.assertEqual(resp.status_code, 302)
        self.member.refresh_from_db()
        self.assertEqual(self.member.role, User.Role.MANAGER)
        self.assertTrue(MembershipAuditLog.objects.filter(organization=self.org, target_user=self.member, action='role_changed').exists())

    def test_admin_can_deactivate_member(self):
        self.client.force_login(self.admin)
        resp = self.client.post(reverse('accounts:organization_toggle_member_active', args=[self.org.pk, self.member.pk]))
        self.assertEqual(resp.status_code, 302)
        self.member.refresh_from_db()
        self.assertFalse(self.member.is_active)

    def test_invitation_created_and_accept_by_matching_email(self):
        self.client.force_login(self.admin)
        resp = self.client.post(reverse('accounts:organization_invite_member', args=[self.org.pk]), {'email': 'outsider@b.com', 'role': 'member'})
        self.assertEqual(resp.status_code, 302)
        invite = OrganizationInvitation.objects.get(email='outsider@b.com', organization=self.org)
        self.assertEqual(invite.status, OrganizationInvitation.Status.PENDING)

        self.client.force_login(self.outsider)
        resp2 = self.client.post(reverse('accounts:accept_invitation', args=[invite.token]))
        self.assertEqual(resp2.status_code, 302)
        self.outsider.refresh_from_db()
        invite.refresh_from_db()
        self.assertEqual(self.outsider.organization_id, self.org.id)
        self.assertEqual(invite.status, OrganizationInvitation.Status.ACCEPTED)

    def test_invitation_wrong_email_rejected(self):
        invite = OrganizationInvitation.objects.create(organization=self.org, email='someoneelse@example.com', role=User.Role.MEMBER, token='tokentest123', invited_by=self.admin, expires_at=timezone.now() + timedelta(days=2))
        self.client.force_login(self.outsider)
        resp = self.client.post(reverse('accounts:accept_invitation', args=[invite.token]))
        self.assertEqual(resp.status_code, 403)
        self.assertContains(resp, 'different email', status_code=403)
        invite.refresh_from_db()
        self.assertEqual(invite.status, OrganizationInvitation.Status.PENDING)

    def test_expired_invitation_not_accepted(self):
        invite = OrganizationInvitation.objects.create(organization=self.org, email='outsider@b.com', role=User.Role.MEMBER, token='expiredtoken123', invited_by=self.admin, expires_at=timezone.now() - timedelta(days=1))
        self.client.force_login(self.outsider)
        resp = self.client.post(reverse('accounts:accept_invitation', args=[invite.token]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'expired')
        invite.refresh_from_db()
        self.assertEqual(invite.status, OrganizationInvitation.Status.EXPIRED)
