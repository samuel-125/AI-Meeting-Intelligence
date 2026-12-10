from __future__ import annotations

from functools import wraps

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def role_required(*roles):
    """Require authenticated user to have one of the given roles (super admin bypass)."""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                from django.contrib.auth.views import redirect_to_login

                return redirect_to_login(request.get_full_path())
            if user.is_super_admin or user.role in set(roles):
                return view_func(request, *args, **kwargs)
            raise PermissionDenied("You do not have permission to access this resource.")

        return _wrapped

    return decorator


class RoleRequiredMixin(LoginRequiredMixin):
    allowed_roles: tuple[str, ...] = ()

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if request.user.is_super_admin:
            return super().dispatch(request, *args, **kwargs)
        if self.allowed_roles and request.user.role not in set(self.allowed_roles):
            raise PermissionDenied("You do not have permission to access this resource.")
        return super().dispatch(request, *args, **kwargs)


class OrganizationPermissionMixin(LoginRequiredMixin):
    """Ensure the user can only access their own organization unless super admin."""

    def get_target_organization(self):
        return None

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        org = self.get_target_organization()
        if org is not None and not request.user.can_view_organization(org):
            raise PermissionDenied("You do not have access to this organization.")
        return super().dispatch(request, *args, **kwargs)
