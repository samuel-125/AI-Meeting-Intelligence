"""
Account and organization models.

These are foundational models created in Phase 1 and extended in Phase 2 for
roles, permissions, and organization management.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


class Organization(models.Model):
    """Organization/workspace that owns meetings and users."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255, unique=True)
    slug = models.SlugField(max_length=255, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(fields=["slug"], name="org_slug_idx"),
            models.Index(fields=["is_active"], name="org_active_idx"),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)[:240] or "organization"
            candidate = base
            counter = 2
            while Organization.objects.exclude(pk=self.pk).filter(slug=candidate).exists():
                suffix = f"-{counter}"
                candidate = f"{base[: max(1, 240 - len(suffix))]}{suffix}"
                counter += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    @property
    def member_count(self) -> int:
        return self.users.count()


class CustomUser(AbstractUser):
    """Application user with organization and role metadata."""

    class Role(models.TextChoices):
        SUPER_ADMIN = "super_admin", "Super Admin"
        ORGANIZATION_ADMIN = "org_admin", "Organization Admin"
        MANAGER = "manager", "Manager"
        MEMBER = "member", "Member"
        # Legacy Phase 1 value kept for compatibility with any existing rows.
        LEGACY_ADMIN = "admin", "Admin (Legacy)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="users",
        null=True,
        blank=True,
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MEMBER)
    job_title = models.CharField(max_length=150, blank=True)
    phone_number = models.CharField(max_length=30, blank=True)
    avatar = models.ImageField(upload_to="avatars/", null=True, blank=True)
    is_email_verified = models.BooleanField(default=False)
    notify_task_updates = models.BooleanField(default=True)
    notify_meeting_updates = models.BooleanField(default=True)
    notify_reminders = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["username"]
        indexes = [
            models.Index(fields=["email"], name="user_email_idx"),
            models.Index(fields=["role"], name="user_role_idx"),
        ]

    def __str__(self) -> str:
        full_name = self.get_full_name().strip()
        return full_name or self.username

    @property
    def is_super_admin(self) -> bool:
        return self.is_superuser or self.role == self.Role.SUPER_ADMIN

    @property
    def is_org_admin(self) -> bool:
        return self.role in {self.Role.ORGANIZATION_ADMIN, self.Role.LEGACY_ADMIN}

    @property
    def is_manager(self) -> bool:
        return self.role == self.Role.MANAGER

    @property
    def is_org_manager(self) -> bool:
        return self.is_org_admin or self.is_manager

    def can_manage_organization(self, organization: Organization | None = None) -> bool:
        if self.is_super_admin:
            return True
        if not self.is_org_admin:
            return False
        if organization is None:
            return self.organization_id is not None
        return self.organization_id == organization.id

    def can_manage_members(self, organization: Organization | None = None) -> bool:
        if self.is_super_admin:
            return True
        if not self.is_org_admin:
            return False
        if organization is None:
            return self.organization_id is not None
        return self.organization_id == organization.id

    def can_view_organization(self, organization: Organization | None = None) -> bool:
        if self.is_super_admin:
            return True
        if organization is None:
            return self.organization_id is not None
        return self.organization_id == organization.id

    def has_role(self, *roles: str) -> bool:
        if self.is_super_admin:
            return True
        return self.role in set(roles)

    def save(self, *args, **kwargs):
        # Keep Django privilege flags aligned with platform super-admin role.
        if self.role == self.Role.SUPER_ADMIN:
            self.is_staff = True
            self.is_superuser = True
        super().save(*args, **kwargs)


class OrganizationInvitation(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        ACCEPTED = 'accepted', 'Accepted'
        EXPIRED = 'expired', 'Expired'
        REVOKED = 'revoked', 'Revoked'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='invitations')
    email = models.EmailField()
    role = models.CharField(max_length=20, choices=CustomUser.Role.choices, default=CustomUser.Role.MEMBER)
    token = models.CharField(max_length=64, unique=True)
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='sent_invitations')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    accepted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='accepted_invitations')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['organization', 'status'], name='org_invite_status_idx'),
            models.Index(fields=['email'], name='org_invite_email_idx'),
        ]

    def __str__(self):
        return f'{self.email} -> {self.organization_id} ({self.status})'

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    def can_accept(self):
        return self.status == self.Status.PENDING and not self.is_expired


class MembershipAuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='membership_audit_logs')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='membership_actions_performed')
    target_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='membership_actions_received')
    action = models.CharField(max_length=100)
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['organization', 'created_at'], name='memaudit_org_created_idx')]

    def __str__(self):
        return f'{self.action} ({self.organization_id})'
