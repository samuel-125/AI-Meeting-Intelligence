from __future__ import annotations

from rest_framework import permissions

from apps.accounts.models import CustomUser


class IsOrganizationMeetingUser(permissions.BasePermission):
    """Authenticated users can access only their org's meeting resources (super admin bypass)."""

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_super_admin:
            return True
        return bool(user.organization_id)

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.is_super_admin:
            return True
        org_id = getattr(obj, "organization_id", None)
        if org_id is None and hasattr(obj, "meeting"):
            org_id = obj.meeting.organization_id
        return bool(org_id and user.organization_id == org_id)


class CanManageMeetingObject(permissions.BasePermission):
    """Write access for org managers/admins or meeting creator (same org). Super admin bypass."""

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        user = request.user
        if user.is_super_admin:
            return True
        meeting = obj if hasattr(obj, "created_by_id") and hasattr(obj, "organization_id") else getattr(obj, "meeting", None)
        if meeting is None:
            return False
        if user.organization_id != meeting.organization_id:
            return False
        if getattr(user, "is_org_manager", False):
            return True
        return meeting.created_by_id == user.id
