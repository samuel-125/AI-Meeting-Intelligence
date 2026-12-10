
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Organization

User = get_user_model()


class DashboardAccessTests(TestCase):
    def test_dashboard_requires_authentication(self):
        response = self.client.get(reverse('dashboard:index'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('accounts:login'), response.url)

    def test_dashboard_loads_for_authenticated_user(self):
        user = User.objects.create_user(username='dashuser', email='dash@example.com', password='StrongPass!234')
        self.client.force_login(user)
        response = self.client.get(reverse('dashboard:index'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Welcome back')
        self.assertContains(response, 'dashuser')
        self.assertContains(response, 'Member')

    def test_dashboard_shows_organization_info(self):
        org = Organization.objects.create(name='Acme', slug='acme')
        user = User.objects.create_user(
            username='orguser', email='orguser@example.com', password='StrongPass!234',
            organization=org, role=User.Role.ORGANIZATION_ADMIN,
        )
        self.client.force_login(user)
        response = self.client.get(reverse('dashboard:index'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Acme')
        self.assertContains(response, 'Organization Admin')

    def test_dashboard_shows_no_org_state(self):
        user = User.objects.create_user(username='solo', email='solo@example.com', password='StrongPass!234')
        self.client.force_login(user)
        response = self.client.get(reverse('dashboard:index'))
        self.assertContains(response, 'No organization')
