
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from apps.accounts.models import Organization
from apps.accounts.tokens import email_verification_token

User = get_user_model()


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class RegistrationTests(TestCase):
    def test_register_creates_inactive_user_and_sends_activation_email(self):
        response = self.client.post(reverse('accounts:register'), {
            'username': 'newuser',
            'email': 'newuser@example.com',
            'first_name': 'New',
            'last_name': 'User',
            'job_title': 'Analyst',
            'password1': 'StrongPass!234',
            'password2': 'StrongPass!234',
        })
        self.assertRedirects(response, reverse('accounts:login'))
        user = User.objects.get(username='newuser')
        self.assertFalse(user.is_active)
        self.assertFalse(user.is_email_verified)
        self.assertEqual(user.role, User.Role.MEMBER)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Activate', mail.outbox[0].subject)

    def test_register_with_organization_creates_org_and_admin_role(self):
        response = self.client.post(reverse('accounts:register'), {
            'username': 'orgowner',
            'email': 'owner@example.com',
            'first_name': 'Org',
            'last_name': 'Owner',
            'job_title': '',
            'create_organization': 'on',
            'organization_name': 'Acme Corp',
            'password1': 'StrongPass!234',
            'password2': 'StrongPass!234',
        })
        self.assertRedirects(response, reverse('accounts:login'))
        user = User.objects.get(username='orgowner')
        org = Organization.objects.get(name='Acme Corp')
        self.assertEqual(user.organization, org)
        self.assertEqual(user.role, User.Role.ORGANIZATION_ADMIN)
        self.assertFalse(user.is_active)

    def test_register_rejects_duplicate_email(self):
        User.objects.create_user(username='u1', email='dup@example.com', password='StrongPass!234')
        response = self.client.post(reverse('accounts:register'), {
            'username': 'u2',
            'email': 'dup@example.com',
            'first_name': 'A',
            'last_name': 'B',
            'password1': 'StrongPass!234',
            'password2': 'StrongPass!234',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'already exists')

    def test_register_rejects_weak_password(self):
        response = self.client.post(reverse('accounts:register'), {
            'username': 'weakling',
            'email': 'weak@example.com',
            'first_name': 'Weak',
            'last_name': 'Pass',
            'password1': '12345678',
            'password2': '12345678',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='weakling').exists())


class ActivationTests(TestCase):
    def test_activation_activates_user(self):
        user = User.objects.create_user(
            username='inactive', email='inactive@example.com', password='StrongPass!234', is_active=False
        )
        user.is_email_verified = False
        user.save(update_fields=['is_email_verified'])
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = email_verification_token.make_token(user)
        response = self.client.get(reverse('accounts:activate', args=[uid, token]))
        self.assertRedirects(response, reverse('accounts:login'))
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(user.is_email_verified)

    def test_activation_invalid_token(self):
        user = User.objects.create_user(
            username='inactive2', email='inactive2@example.com', password='StrongPass!234', is_active=False
        )
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        response = self.client.get(reverse('accounts:activate', args=[uid, 'bad-token']))
        self.assertRedirects(response, reverse('accounts:login'))
        user.refresh_from_db()
        self.assertFalse(user.is_active)


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='alice', email='alice@example.com', password='StrongPass!234',
            is_active=True, is_email_verified=True,
        )

    def test_login_success(self):
        response = self.client.post(reverse('accounts:login'), {
            'username': 'alice',
            'password': 'StrongPass!234',
        })
        self.assertRedirects(response, reverse('dashboard:index'))
        dashboard = self.client.get(reverse('dashboard:index'))
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, 'alice')

    def test_login_invalid_password(self):
        response = self.client.post(reverse('accounts:login'), {
            'username': 'alice',
            'password': 'wrong',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Login failed')

    def test_logout_requires_post_and_logs_out(self):
        self.client.force_login(self.user)
        get_response = self.client.get(reverse('accounts:logout'))
        self.assertEqual(get_response.status_code, 405)
        response = self.client.post(reverse('accounts:logout'))
        self.assertRedirects(response, reverse('accounts:login'))

    def test_login_redirects_authenticated_user(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('accounts:login'))
        self.assertRedirects(response, reverse('dashboard:index'))


class PasswordValidationTests(TestCase):
    def test_password_change_requires_login(self):
        response = self.client.get(reverse('accounts:password_change'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('accounts:login'), response.url)

    def test_password_change_success(self):
        user = User.objects.create_user(username='pwuser', email='pw@example.com', password='StrongPass!234')
        self.client.force_login(user)
        response = self.client.post(reverse('accounts:password_change'), {
            'old_password': 'StrongPass!234',
            'new_password1': 'NewStrongPass!456',
            'new_password2': 'NewStrongPass!456',
        })
        self.assertRedirects(response, reverse('accounts:password_change_done'))
        user.refresh_from_db()
        self.assertTrue(user.check_password('NewStrongPass!456'))

    def test_password_reset_flow(self):
        user = User.objects.create_user(username='resetuser', email='reset@example.com', password='StrongPass!234')
        response = self.client.post(reverse('accounts:password_reset'), {'email': 'reset@example.com'})
        self.assertRedirects(response, reverse('accounts:password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Reset', mail.outbox[0].subject)


class RolePermissionTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name='Org A', slug='org-a')
        self.other_org = Organization.objects.create(name='Org B', slug='org-b')
        self.super_admin = User.objects.create_user(
            username='super', email='super@example.com', password='StrongPass!234',
            role=User.Role.SUPER_ADMIN, is_superuser=True, is_staff=True,
        )
        self.org_admin = User.objects.create_user(
            username='orgadmin', email='orgadmin@example.com', password='StrongPass!234',
            role=User.Role.ORGANIZATION_ADMIN, organization=self.org,
        )
        self.manager = User.objects.create_user(
            username='manager', email='manager@example.com', password='StrongPass!234',
            role=User.Role.MANAGER, organization=self.org,
        )
        self.member = User.objects.create_user(
            username='member', email='member@example.com', password='StrongPass!234',
            role=User.Role.MEMBER, organization=self.org,
        )

    def test_org_admin_can_edit_own_org(self):
        self.client.force_login(self.org_admin)
        response = self.client.post(reverse('accounts:organization_edit', args=[self.org.pk]), {
            'name': 'Org A Updated',
            'description': 'Updated',
            'is_active': 'on',
        })
        self.assertRedirects(response, reverse('accounts:organization_detail', args=[self.org.pk]))
        self.org.refresh_from_db()
        self.assertEqual(self.org.name, 'Org A Updated')

    def test_manager_cannot_edit_org(self):
        self.client.force_login(self.manager)
        response = self.client.get(reverse('accounts:organization_edit', args=[self.org.pk]))
        self.assertEqual(response.status_code, 403)

    def test_member_cannot_assign_members(self):
        self.client.force_login(self.member)
        response = self.client.post(reverse('accounts:organization_assign_member', args=[self.org.pk]), {
            'username': 'manager',
            'role': User.Role.MEMBER,
        })
        self.assertEqual(response.status_code, 403)

    def test_org_admin_can_assign_member(self):
        new_user = User.objects.create_user(username='newbie', email='newbie@example.com', password='StrongPass!234')
        self.client.force_login(self.org_admin)
        response = self.client.post(reverse('accounts:organization_assign_member', args=[self.org.pk]), {
            'username': 'newbie',
            'role': User.Role.MEMBER,
        })
        self.assertRedirects(response, reverse('accounts:organization_detail', args=[self.org.pk]))
        new_user.refresh_from_db()
        self.assertEqual(new_user.organization_id, self.org.id)
        self.assertEqual(new_user.role, User.Role.MEMBER)

    def test_super_admin_can_access_org_list(self):
        self.client.force_login(self.super_admin)
        response = self.client.get(reverse('accounts:organization_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Org A')
        self.assertContains(response, 'Org B')


class OrganizationIsolationTests(TestCase):
    def setUp(self):
        self.org_a = Organization.objects.create(name='Alpha', slug='alpha')
        self.org_b = Organization.objects.create(name='Beta', slug='beta')
        self.admin_a = User.objects.create_user(
            username='admin_a', email='admina@example.com', password='StrongPass!234',
            role=User.Role.ORGANIZATION_ADMIN, organization=self.org_a,
        )
        self.member_b = User.objects.create_user(
            username='member_b', email='memberb@example.com', password='StrongPass!234',
            role=User.Role.MEMBER, organization=self.org_b,
        )

    def test_user_cannot_view_other_organization_detail(self):
        self.client.force_login(self.admin_a)
        response = self.client.get(reverse('accounts:organization_detail', args=[self.org_b.pk]))
        self.assertEqual(response.status_code, 403)

    def test_user_cannot_edit_other_organization(self):
        self.client.force_login(self.admin_a)
        response = self.client.post(reverse('accounts:organization_edit', args=[self.org_b.pk]), {
            'name': 'Hacked', 'description': '', 'is_active': 'on'
        })
        self.assertEqual(response.status_code, 403)
        self.org_b.refresh_from_db()
        self.assertEqual(self.org_b.name, 'Beta')

    def test_user_cannot_assign_member_to_other_organization(self):
        outsider = User.objects.create_user(username='outsider', email='outsider@example.com', password='StrongPass!234')
        self.client.force_login(self.admin_a)
        response = self.client.post(reverse('accounts:organization_assign_member', args=[self.org_b.pk]), {
            'username': 'outsider', 'role': User.Role.MEMBER,
        })
        self.assertEqual(response.status_code, 403)
        outsider.refresh_from_db()
        self.assertIsNone(outsider.organization_id)

    def test_user_cannot_remove_member_from_other_organization(self):
        self.client.force_login(self.admin_a)
        response = self.client.post(
            reverse('accounts:organization_remove_member', args=[self.org_b.pk, self.member_b.pk])
        )
        self.assertEqual(response.status_code, 403)
        self.member_b.refresh_from_db()
        self.assertEqual(self.member_b.organization_id, self.org_b.id)

    def test_org_list_scoped_for_non_super_admin(self):
        # org_admin is not allowed to list all orgs via org list (role allowed but queryset scoped)
        # manager is allowed by view but scoped
        manager_a = User.objects.create_user(
            username='mgr_a', email='mgra@example.com', password='StrongPass!234',
            role=User.Role.MANAGER, organization=self.org_a,
        )
        self.client.force_login(manager_a)
        response = self.client.get(reverse('accounts:organization_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Alpha')
        self.assertNotContains(response, 'Beta')


class ProtectedRouteTests(TestCase):
    def test_dashboard_requires_login(self):
        response = self.client.get(reverse('dashboard:index'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)

    def test_profile_requires_login(self):
        response = self.client.get(reverse('accounts:profile'))
        self.assertEqual(response.status_code, 302)

    def test_organization_create_requires_login(self):
        response = self.client.get(reverse('accounts:organization_create'))
        self.assertEqual(response.status_code, 302)

    def test_settings_requires_login(self):
        response = self.client.get(reverse('accounts:settings'))
        self.assertEqual(response.status_code, 302)
from datetime import timedelta

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import MembershipAuditLog, Organization, OrganizationInvitation


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class OrganizationInvitationTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name='Invite Org', slug='invite-org')
        self.admin = User.objects.create_user(
            username='invadmin', email='invadmin@example.com', password='StrongPass!234',
            role=User.Role.ORGANIZATION_ADMIN, organization=self.org,
        )
        self.invitee = User.objects.create_user(
            username='invitee', email='invitee@example.com', password='StrongPass!234',
            role=User.Role.MEMBER,
        )
        self.other_user = User.objects.create_user(
            username='other', email='other@example.com', password='StrongPass!234',
            role=User.Role.MEMBER,
        )

    def test_invitation_creation_stores_token_and_sends_email(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse('accounts:organization_invite_member', args=[self.org.pk]),
            {'email': 'invitee@example.com', 'role': User.Role.MANAGER},
        )
        self.assertRedirects(response, reverse('accounts:organization_detail', args=[self.org.pk]))

        invite = OrganizationInvitation.objects.get(organization=self.org, email='invitee@example.com')
        self.assertEqual(invite.status, OrganizationInvitation.Status.PENDING)
        self.assertEqual(invite.role, User.Role.MANAGER)
        self.assertEqual(invite.invited_by_id, self.admin.id)
        self.assertTrue(invite.token)
        self.assertGreaterEqual(len(invite.token), 20)
        self.assertTrue(MembershipAuditLog.objects.filter(organization=self.org, action='invited_member').exists())

        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertIn('Invitation to join', msg.subject)
        self.assertIn(invite.token, msg.body)
        accept_url = reverse('accounts:accept_invitation', kwargs={'token': invite.token})
        self.assertIn(accept_url, msg.body)
        # HTML alternative contains the same exact URL
        self.assertEqual(len(msg.alternatives), 1)
        html_body, mime = msg.alternatives[0]
        self.assertEqual(mime, 'text/html')
        self.assertIn(accept_url, html_body)
        self.assertIn(f'href="http://testserver{accept_url}"', html_body)

    def test_invitation_url_token_matches_stored_token_exactly(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse('accounts:organization_invite_member', args=[self.org.pk]),
            {'email': 'invitee@example.com', 'role': User.Role.MEMBER},
        )
        invite = OrganizationInvitation.objects.get(email='invitee@example.com')
        accept_path = reverse('accounts:accept_invitation', kwargs={'token': invite.token})
        # The token embedded in the URL is the stored token (no alteration).
        self.assertIn(invite.token, accept_path)
        self.assertNotIn('%3D', accept_path)
        self.assertNotIn('=', accept_path.split('/')[-3])  # token segment has no '='

    def test_successful_acceptance_assigns_org_and_role(self):
        invite = OrganizationInvitation.objects.create(
            organization=self.org,
            email='invitee@example.com',
            role=User.Role.MANAGER,
            token='validtoken1234567890ABCDEFGHijklmn',
            invited_by=self.admin,
            expires_at=timezone.now() + timedelta(days=7),
        )
        self.client.force_login(self.invitee)
        response = self.client.post(reverse('accounts:accept_invitation', args=[invite.token]))
        self.assertRedirects(response, reverse('accounts:organization_detail', args=[self.org.pk]))

        self.invitee.refresh_from_db()
        invite.refresh_from_db()
        self.assertEqual(self.invitee.organization_id, self.org.id)
        self.assertEqual(self.invitee.role, User.Role.MANAGER)
        self.assertEqual(invite.status, OrganizationInvitation.Status.ACCEPTED)
        self.assertEqual(invite.accepted_by_id, self.invitee.id)
        self.assertIsNotNone(invite.accepted_at)
        self.assertTrue(
            MembershipAuditLog.objects.filter(
                organization=self.org, action='invitation_accepted', target_user=self.invitee
            ).exists()
        )

    def test_accept_invitation_get_renders_confirmation(self):
        invite = OrganizationInvitation.objects.create(
            organization=self.org, email='invitee@example.com', role=User.Role.MEMBER,
            token='gettoken1234567890', invited_by=self.admin,
            expires_at=timezone.now() + timedelta(days=7),
        )
        self.client.force_login(self.invitee)
        response = self.client.get(reverse('accounts:accept_invitation', args=[invite.token]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Join Invite Org')
        self.assertContains(response, 'invitee@example.com')

    def test_invalid_token_shows_friendly_error_not_404_page(self):
        self.client.force_login(self.invitee)
        response = self.client.get(reverse('accounts:accept_invitation', args=['does-not-exist-token']))
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, 'Invalid invitation link', status_code=404)
        self.assertNotContains(response, 'No OrganizationInvitation matches', status_code=404)

    def test_expired_invitation_shows_friendly_page(self):
        invite = OrganizationInvitation.objects.create(
            organization=self.org, email='invitee@example.com', role=User.Role.MEMBER,
            token='expiredtokenABC123', invited_by=self.admin,
            expires_at=timezone.now() - timedelta(minutes=1),
        )
        self.client.force_login(self.invitee)
        response = self.client.get(reverse('accounts:accept_invitation', args=[invite.token]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'expired')
        invite.refresh_from_db()
        self.assertEqual(invite.status, OrganizationInvitation.Status.EXPIRED)

    def test_revoked_invitation_cannot_be_accepted(self):
        invite = OrganizationInvitation.objects.create(
            organization=self.org, email='invitee@example.com', role=User.Role.MEMBER,
            token='revokedtokenABC123', invited_by=self.admin,
            expires_at=timezone.now() + timedelta(days=7),
            status=OrganizationInvitation.Status.REVOKED,
        )
        self.client.force_login(self.invitee)
        response = self.client.get(reverse('accounts:accept_invitation', args=[invite.token]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'revoked')
        response_post = self.client.post(reverse('accounts:accept_invitation', args=[invite.token]))
        self.assertEqual(response_post.status_code, 200)
        invite.refresh_from_db()
        self.assertEqual(invite.status, OrganizationInvitation.Status.REVOKED)

    def test_already_accepted_invitation_cannot_be_reused(self):
        invite = OrganizationInvitation.objects.create(
            organization=self.org, email='invitee@example.com', role=User.Role.MEMBER,
            token='acceptedtokenABC123', invited_by=self.admin,
            expires_at=timezone.now() + timedelta(days=7),
            status=OrganizationInvitation.Status.ACCEPTED,
            accepted_at=timezone.now() - timedelta(days=1),
            accepted_by=self.invitee,
        )
        self.client.force_login(self.invitee)
        response = self.client.get(reverse('accounts:accept_invitation', args=[invite.token]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'already been accepted')

    def test_email_mismatch_rejected(self):
        invite = OrganizationInvitation.objects.create(
            organization=self.org, email='invitee@example.com', role=User.Role.MEMBER,
            token='mismatchtokenABC123', invited_by=self.admin,
            expires_at=timezone.now() + timedelta(days=7),
        )
        self.client.force_login(self.other_user)
        response = self.client.post(reverse('accounts:accept_invitation', args=[invite.token]))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'different email', status_code=403)
        invite.refresh_from_db()
        self.assertEqual(invite.status, OrganizationInvitation.Status.PENDING)
        self.other_user.refresh_from_db()
        self.assertIsNone(self.other_user.organization_id)

    def test_unauthenticated_user_sees_login_and_register_continue_links(self):
        invite = OrganizationInvitation.objects.create(
            organization=self.org, email='invitee@example.com', role=User.Role.MEMBER,
            token='anontokenABC123456', invited_by=self.admin,
            expires_at=timezone.now() + timedelta(days=7),
        )
        accept_url = reverse('accounts:accept_invitation', args=[invite.token])
        response = self.client.get(accept_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Sign in to continue')
        self.assertContains(response, 'Create account')
        self.assertContains(response, 'next=%2Faccounts%2Finvitations%2FanontokenABC123456%2Faccept%2F')

    def test_unauthenticated_user_can_login_and_continue_acceptance(self):
        invite = OrganizationInvitation.objects.create(
            organization=self.org, email='invitee@example.com', role=User.Role.MEMBER,
            token='continuetokenABC123', invited_by=self.admin,
            expires_at=timezone.now() + timedelta(days=7),
        )
        accept_url = reverse('accounts:accept_invitation', args=[invite.token])
        login_url = reverse('accounts:login')
        response = self.client.post(f'{login_url}?next={accept_url}', {
            'username': 'invitee',
            'password': 'StrongPass!234',
            'next': accept_url,
        })
        self.assertRedirects(response, accept_url)
        # Now accept after login
        response2 = self.client.post(accept_url)
        self.assertRedirects(response2, reverse('accounts:organization_detail', args=[self.org.pk]))
        self.invitee.refresh_from_db()
        invite.refresh_from_db()
        self.assertEqual(self.invitee.organization_id, self.org.id)
        self.assertEqual(invite.status, OrganizationInvitation.Status.ACCEPTED)

    def test_duplicate_acceptance_prevented(self):
        invite = OrganizationInvitation.objects.create(
            organization=self.org, email='invitee@example.com', role=User.Role.MEMBER,
            token='dupetokenABC1234567', invited_by=self.admin,
            expires_at=timezone.now() + timedelta(days=7),
        )
        self.client.force_login(self.invitee)
        first = self.client.post(reverse('accounts:accept_invitation', args=[invite.token]))
        self.assertEqual(first.status_code, 302)
        # Second attempt (already accepted)
        second = self.client.post(reverse('accounts:accept_invitation', args=[invite.token]))
        self.assertEqual(second.status_code, 200)
        self.assertContains(second, 'already been accepted')
        invite.refresh_from_db()
        self.assertEqual(invite.status, OrganizationInvitation.Status.ACCEPTED)

    def test_invitation_token_uniqueness_enforced(self):
        OrganizationInvitation.objects.create(
            organization=self.org, email='a@example.com', role=User.Role.MEMBER,
            token='uniquetoken12345678', invited_by=self.admin,
            expires_at=timezone.now() + timedelta(days=7),
        )
        from django.db import IntegrityError, transaction
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                OrganizationInvitation.objects.create(
                    organization=self.org, email='b@example.com', role=User.Role.MEMBER,
                    token='uniquetoken12345678', invited_by=self.admin,
                    expires_at=timezone.now() + timedelta(days=7),
                )

    def test_accept_invitation_with_urlencoded_safe_token_round_trip(self):
        # token_urlsafe tokens can contain '-' and '_'; they round-trip safely in URLs.
        token = 'abcDEF12345_-_xyzABC67890token'
        invite = OrganizationInvitation.objects.create(
            organization=self.org, email='invitee@example.com', role=User.Role.MEMBER,
            token=token, invited_by=self.admin,
            expires_at=timezone.now() + timedelta(days=7),
        )
        accept_url = reverse('accounts:accept_invitation', kwargs={'token': token})
        self.client.force_login(self.invitee)
        response = self.client.post(accept_url)
        self.assertRedirects(response, reverse('accounts:organization_detail', args=[self.org.pk]))
        invite.refresh_from_db()
        self.assertEqual(invite.status, OrganizationInvitation.Status.ACCEPTED)

    def test_existing_member_cannot_be_invited_again(self):
        # invitee is not in org; make them in org
        self.invitee.organization = self.org
        self.invitee.save(update_fields=['organization'])
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse('accounts:organization_invite_member', args=[self.org.pk]),
            {'email': 'invitee@example.com', 'role': User.Role.MEMBER},
        )
        self.assertRedirects(response, reverse('accounts:organization_detail', args=[self.org.pk]))
        self.assertFalse(OrganizationInvitation.objects.filter(email='invitee@example.com', organization=self.org).exists())

    def test_corrupted_token_with_extra_character_is_rejected_without_guessing(self):
        # Simulates the reported case where a stray '=' was introduced into the token.
        real_token = '92F4sPlKpL8mWCzLMSAcPhkvkNbeROLYPmRBnfjt1eU'
        OrganizationInvitation.objects.create(
            organization=self.org, email='invitee@example.com', role=User.Role.MEMBER,
            token=real_token, invited_by=self.admin,
            expires_at=timezone.now() + timedelta(days=7),
        )
        corrupted = '92F4sPlKpL8mWCz=LMSAcPhkvkNbeROLYPmRBnfjt1eU'
        self.client.force_login(self.invitee)
        response = self.client.get(reverse('accounts:accept_invitation', args=[corrupted]))
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, 'Invalid invitation link', status_code=404)
        invite = OrganizationInvitation.objects.get(token=real_token)
        self.assertEqual(invite.status, OrganizationInvitation.Status.PENDING)

    def test_invitation_email_raw_mime_contains_intact_accept_url(self):
        """
        Regression: quoted-printable soft breaks must not split the invitation URL.
        The console backend prints raw MIME; a QP soft break ("=\\n") inside the URL
        becomes a literal '=' when copied, producing /accounts/invitatio%3D...
        """
        from django.test import RequestFactory
        from apps.accounts.views import _build_invitation_email_message

        invite = OrganizationInvitation.objects.create(
            organization=self.org,
            email='mimecheck@example.com',
            role=User.Role.MEMBER,
            token='aF7XR9I5S3FzhCjVTtFwAaGl5CRjqn7WSfpJUtz1Qyg',
            invited_by=self.admin,
            expires_at=timezone.now() + timedelta(days=7),
        )
        rf = RequestFactory(HTTP_HOST='127.0.0.1:8000')
        req = rf.post('/accounts/organizations/000/invitations/create/')
        msg = _build_invitation_email_message(req, invite)
        raw = msg.message().as_string()

        accept_path = reverse('accounts:accept_invitation', args=[invite.token])
        expected_url = f'http://127.0.0.1:8000{accept_path}'

        # Exact path/URL must survive MIME generation as contiguous strings.
        self.assertIn('/accounts/invitations/', raw)
        self.assertIn(accept_path, raw)
        self.assertIn(expected_url, raw)

        # The specific corruption reported: "invitatio=" (QP soft break mid-word).
        self.assertNotIn('invitatio=\n', raw)
        self.assertNotIn('invitatio=\r\n', raw)
        # No QP soft break may appear anywhere inside the accept URL.
        self.assertNotIn('accept/=\n', raw)

        # Decode quoted-printable bodies (if any) and confirm URL is intact there too.
        import quopri
        for part in msg.message().walk():
            if part.get_content_maintype() == 'multipart':
                continue
            payload = part.get_payload(decode=True)
            self.assertIsNotNone(payload)
            decoded_text = payload.decode('utf-8')
            self.assertIn('/accounts/invitations/', decoded_text)
            self.assertIn(accept_path, decoded_text)
            self.assertIn(expected_url, decoded_text)
            self.assertNotIn('invitatio=', decoded_text.replace(expected_url, ''))

    def test_invitation_accept_url_round_trip(self):
        """The generated accept URL resolves to the accept view (no routing mismatch)."""
        from django.test import RequestFactory
        from django.urls import resolve
        from apps.accounts.views import _build_invitation_accept_url

        invite = OrganizationInvitation.objects.create(
            organization=self.org,
            email='roundtrip@example.com',
            role=User.Role.MEMBER,
            token='bF7XR9I5S3FzhCjVTtFwAaGl5CRjqn7WSfpJUtz1Qyg',
            invited_by=self.admin,
            expires_at=timezone.now() + timedelta(days=7),
        )
        rf = RequestFactory(HTTP_HOST='127.0.0.1:8000')
        req = rf.post('/accounts/organizations/000/invitations/create/')
        url = _build_invitation_accept_url(req, invite.token)
        self.assertTrue(url.startswith('http://127.0.0.1:8000/accounts/invitations/'))
        self.assertTrue(url.endswith('/accept/'))
        # Path resolves to the expected view name.
        match = resolve(accept_path := reverse('accounts:accept_invitation', args=[invite.token]))
        self.assertEqual(match.url_name, 'accept_invitation')
        self.assertEqual(match.kwargs['token'], invite.token)
