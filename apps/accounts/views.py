from __future__ import annotations

from datetime import timedelta
import secrets

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (
    PasswordChangeDoneView,
    PasswordChangeView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.core.exceptions import PermissionDenied
from django.core.mail import EmailMultiAlternatives, send_mail
from django.db import transaction
from django.db.models import Count
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import url_has_allowed_host_and_scheme, urlsafe_base64_decode, urlsafe_base64_encode
from urllib.parse import urlencode
from django.views.decorators.http import require_http_methods, require_POST
from django.views.generic import DetailView, ListView

from .decorators import RoleRequiredMixin
from .forms import (
    BootstrapPasswordResetForm,
    BootstrapSetPasswordForm,
    LoginForm,
    MemberAssignmentForm,
    OrganizationForm,
    ProfileForm,
    UserRegistrationForm,
)
from .models import Organization, OrganizationInvitation, MembershipAuditLog
from .tokens import email_verification_token

User = get_user_model()


def _get_safe_next(request: HttpRequest) -> str:
    """Return a safe local next URL from GET/POST, or empty string."""
    next_url = (request.POST.get("next") or request.GET.get("next") or "").strip()
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return ""


def _safe_redirect(request: HttpRequest, fallback: str = "dashboard:index") -> HttpResponse:
    next_url = _get_safe_next(request)
    if next_url:
        return redirect(next_url)
    return redirect(fallback)


def _send_activation_email(request: HttpRequest, user) -> None:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_verification_token.make_token(user)
    activation_url = request.build_absolute_uri(
        reverse("accounts:activate", kwargs={"uidb64": uid, "token": token})
    )
    subject = "Activate your Meeting Intelligence account"
    message = render_to_string(
        "accounts/emails/activation_email.txt",
        {
            "user": user,
            "activation_url": activation_url,
        },
    )
    send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)


def _build_invitation_accept_url(request: HttpRequest, token: str) -> str:
    """Build the absolute invitation acceptance URL from the stored token."""
    return request.build_absolute_uri(
        reverse("accounts:accept_invitation", kwargs={"token": token})
    )


def _build_invitation_email_message(request: HttpRequest, invite: OrganizationInvitation) -> EmailMultiAlternatives:
    """Build the invitation email message.

    Uses 8bit transfer encoding so long invitation URLs are not broken by
    quoted-printable soft line breaks (which can corrupt copied/console links).
    """
    from email import encoders

    invite_url = _build_invitation_accept_url(request, invite.token)
    context = {"invitation": invite, "invite_url": invite_url}
    subject = f"Invitation to join {invite.organization.name}"
    text_body = render_to_string("accounts/emails/invitation_email.txt", context)
    html_body = render_to_string("accounts/emails/invitation_email.html", context)
    message = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[invite.email],
    )
    message.attach_alternative(html_body, "text/html")

    # Build the MIME object and force 8bit CTE to keep the URL intact.
    # (QP soft breaks like "=\n" are valid MIME but break console-copied URLs.)
    email_obj = message.message()
    for part in email_obj.walk():
        if part.get_content_maintype() == "multipart":
            continue
        payload = part.get_payload(decode=True)
        if payload is None:
            continue
        part.set_payload(payload)
        if "Content-Transfer-Encoding" in part:
            del part["Content-Transfer-Encoding"]
        encoders.encode_7or8bit(part)

    # Send the pre-built message object via Django's backend by attaching it to
    # a thin wrapper that returns it.
    message._prepared_message = email_obj
    original_message = message.message
    message.message = lambda: message._prepared_message  # type: ignore[method-assign]
    # keep reference to original for debugging/tests if needed
    message._original_message = original_message  # type: ignore[attr-defined]
    return message


def _send_invitation_email(request: HttpRequest, invite: OrganizationInvitation) -> None:
    """Send invitation email with a clickable HTML link and plain-text fallback."""
    message = _build_invitation_email_message(request, invite)
    message.send(fail_silently=False)


@require_http_methods(["GET", "POST"])
def register_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        next_url = _get_safe_next(request)
        if next_url:
            return redirect(next_url)
        return redirect("dashboard:index")

    next_url = _get_safe_next(request)
    if next_url:
        request.session["accounts_post_activation_next"] = next_url
    form = UserRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        try:
            _send_activation_email(request, user)
            messages.success(
                request,
                "Account created. Please check your email for an activation link before logging in.",
            )
        except Exception:
            # User is created but email delivery failed; allow resend by re-registering is not ideal,
            # so surface a clear message.
            messages.warning(
                request,
                "Account created, but the activation email could not be sent. Contact an administrator.",
            )
        login_url = reverse("accounts:login")
        if next_url:
            login_url = f"{login_url}?{urlencode({'next': next_url})}"
        return redirect(login_url)

    return render(request, "accounts/register.html", {"form": form, "next": next_url})


@require_http_methods(["GET", "POST"])
def login_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        next_url = _get_safe_next(request)
        if next_url:
            return redirect(next_url)
        return redirect("dashboard:index")

    next_url = _get_safe_next(request)
    if next_url:
        request.session["accounts_post_activation_next"] = next_url
    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            user = form.get_user()
            if not user.is_email_verified and not user.is_superuser:
                messages.warning(
                    request,
                    "Your email is not verified yet. You can still sign in, but please verify your email.",
                )
            login(request, user)
            messages.success(request, f"Welcome back, {user.get_short_name() or user.username}.")
            return _safe_redirect(request, fallback="dashboard:index")
        messages.error(request, "Login failed. Please check your username and password.")

    return render(request, "accounts/login.html", {"form": form, "next": next_url})


@require_POST
def logout_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        logout(request)
        messages.success(request, "You have been logged out.")
    return redirect("accounts:login")


@require_http_methods(["GET"])
def activate_account_view(request: HttpRequest, uidb64: str, token: str) -> HttpResponse:
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user is not None and email_verification_token.check_token(user, token):
        if not user.is_active or not user.is_email_verified:
            user.is_active = True
            user.is_email_verified = True
            user.save(update_fields=["is_active", "is_email_verified", "updated_at"])
        messages.success(request, "Your account has been activated. You can now log in.")
        next_url = request.session.pop("accounts_post_activation_next", "")
        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(f"{reverse('accounts:login')}?{urlencode({'next': next_url})}")
        return redirect("accounts:login")

    messages.error(request, "The activation link is invalid or has expired.")
    return redirect("accounts:login")


@login_required
@require_http_methods(["GET", "POST"])
def profile_view(request: HttpRequest) -> HttpResponse:
    form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your profile has been updated.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"form": form})


@login_required
@require_http_methods(["GET", "POST"])
def account_settings_view(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        user = request.user
        user.notify_task_updates = request.POST.get('notify_task_updates') == 'on'
        user.notify_meeting_updates = request.POST.get('notify_meeting_updates') == 'on'
        user.notify_reminders = request.POST.get('notify_reminders') == 'on'
        user.save(update_fields=['notify_task_updates', 'notify_meeting_updates', 'notify_reminders', 'updated_at'])
        messages.success(request, 'Notification preferences updated.')
        return redirect('accounts:settings')
    return render(request, "accounts/settings.html")


class RoleRequiredMixinLocal(RoleRequiredMixin):
    """Alias for clarity in this module."""
    pass


class OrganizationListView(RoleRequiredMixinLocal, ListView):
    model = Organization
    template_name = "accounts/organization_list.html"
    context_object_name = "organizations"
    allowed_roles = (User.Role.ORGANIZATION_ADMIN, User.Role.LEGACY_ADMIN, User.Role.MANAGER)

    def get_queryset(self):
        qs = Organization.objects.annotate(member_count_annotated=Count("users")).order_by("name")
        if self.request.user.is_super_admin:
            return qs
        if self.request.user.organization_id:
            return qs.filter(pk=self.request.user.organization_id)
        return qs.none()


class OrganizationDetailView(LoginRequiredMixin, DetailView):
    model = Organization
    template_name = "accounts/organization_detail.html"
    context_object_name = "organization"

    def get_object(self, queryset=None):
        org = super().get_object(queryset)
        if not self.request.user.can_view_organization(org):
            raise PermissionDenied("You do not have access to this organization.")
        return org

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        org = self.object
        members = org.users.all().order_by("username")
        context["members"] = members
        context["can_manage"] = self.request.user.can_manage_organization(org)
        context["member_form"] = MemberAssignmentForm(organization=org, actor=self.request.user)
        context["role_choices"] = User.Role.choices
        if context["can_manage"]:
            context["invitations"] = org.invitations.all()[:20]
            context["audit_logs"] = org.membership_audit_logs.select_related('actor','target_user')[:20]
        else:
            context["invitations"] = []
            context["audit_logs"] = []
        return context


@login_required
@require_http_methods(["GET", "POST"])
def organization_create_view(request: HttpRequest) -> HttpResponse:
    user = request.user
    # Super admins may create organizations. Users without an organization may create one
    # and become its Organization Admin. Existing org members must not create another org.
    if not (user.is_super_admin or user.organization_id is None):
        raise PermissionDenied("You already belong to an organization and cannot create another.")

    form = OrganizationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        org = form.save()
        if not user.is_super_admin and user.organization_id is None:
            user.organization = org
            user.role = User.Role.ORGANIZATION_ADMIN
            user.save(update_fields=["organization", "role", "updated_at"])
        messages.success(request, "Organization created successfully.")
        return redirect("accounts:organization_detail", pk=org.pk)
    return render(request, "accounts/organization_form.html", {"form": form, "mode": "create"})


@login_required
@require_http_methods(["GET", "POST"])
def organization_edit_view(request: HttpRequest, pk) -> HttpResponse:
    org = get_object_or_404(Organization, pk=pk)
    if not request.user.can_manage_organization(org):
        raise PermissionDenied("You do not have permission to edit this organization.")

    form = OrganizationForm(request.POST or None, instance=org)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Organization updated successfully.")
        return redirect("accounts:organization_detail", pk=org.pk)
    return render(
        request,
        "accounts/organization_form.html",
        {"form": form, "mode": "edit", "organization": org},
    )


@login_required
@require_POST
def organization_assign_member_view(request: HttpRequest, pk) -> HttpResponse:
    org = get_object_or_404(Organization, pk=pk)
    if not request.user.can_manage_members(org):
        raise PermissionDenied("You do not have permission to manage members.")

    form = MemberAssignmentForm(request.POST, organization=org, actor=request.user)
    if form.is_valid():
        member = form.save()
        messages.success(request, f"User '{member.username}' was assigned to {org.name}.")
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    return redirect("accounts:organization_detail", pk=org.pk)


@login_required
@require_POST
def organization_remove_member_view(request: HttpRequest, pk, user_id) -> HttpResponse:
    org = get_object_or_404(Organization, pk=pk)
    if not request.user.can_manage_members(org):
        raise PermissionDenied("You do not have permission to manage members.")

    member = get_object_or_404(User, pk=user_id, organization=org)
    if member.pk == request.user.pk:
        messages.error(request, "You cannot remove yourself from the organization here.")
        return redirect("accounts:organization_detail", pk=org.pk)
    if member.is_super_admin and not request.user.is_super_admin:
        raise PermissionDenied("Only a super admin can remove a super admin.")

    member.organization = None
    if member.role in {User.Role.ORGANIZATION_ADMIN, User.Role.MANAGER, User.Role.LEGACY_ADMIN}:
        member.role = User.Role.MEMBER
    member.save(update_fields=["organization", "role", "updated_at"])
    messages.success(request, f"User '{member.username}' was removed from {org.name}.")
    return redirect("accounts:organization_detail", pk=org.pk)


class AppPasswordResetView(PasswordResetView):
    template_name = "accounts/password_reset_form.html"
    email_template_name = "accounts/emails/password_reset_email.txt"
    subject_template_name = "accounts/emails/password_reset_subject.txt"
    form_class = BootstrapPasswordResetForm
    success_url = reverse_lazy("accounts:password_reset_done")


class AppPasswordResetDoneView(PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


class AppPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    form_class = BootstrapSetPasswordForm
    success_url = reverse_lazy("accounts:password_reset_complete")


class AppPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"


class AppPasswordChangeView(PasswordChangeView):
    template_name = "accounts/password_change_form.html"
    success_url = reverse_lazy("accounts:password_change_done")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        for field in form.fields.values():
            existing = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{existing} form-control".strip()
        return form

    def form_valid(self, form):
        messages.success(self.request, "Your password was changed successfully.")
        return super().form_valid(form)


class AppPasswordChangeDoneView(PasswordChangeDoneView):
    template_name = "accounts/password_change_done.html"


def _log_membership(org, actor, target_user, action, details=''):
    MembershipAuditLog.objects.create(organization=org, actor=actor, target_user=target_user, action=action, details=details[:1000])


@login_required
@require_POST
def organization_update_member_role_view(request: HttpRequest, pk, user_id) -> HttpResponse:
    org = get_object_or_404(Organization, pk=pk)
    if not request.user.can_manage_members(org):
        raise PermissionDenied("You do not have permission to manage members.")
    member = get_object_or_404(User, pk=user_id, organization=org)
    new_role = (request.POST.get('role') or '').strip()
    allowed = {User.Role.ORGANIZATION_ADMIN, User.Role.MANAGER, User.Role.MEMBER, User.Role.LEGACY_ADMIN}
    if new_role not in allowed:
        messages.error(request, 'Invalid role.')
        return redirect('accounts:organization_detail', pk=org.pk)
    if member.pk == request.user.pk and new_role != member.role:
        messages.error(request, 'You cannot change your own role here.')
        return redirect('accounts:organization_detail', pk=org.pk)
    if member.is_super_admin and not request.user.is_super_admin:
        raise PermissionDenied('Only a super admin can modify a super admin.')
    old_role = member.role
    member.role = new_role
    if new_role == User.Role.ORGANIZATION_ADMIN:
        # keep as org admin; do not grant django superuser
        pass
    member.save(update_fields=['role', 'updated_at'])
    _log_membership(org, request.user, member, 'role_changed', f'{old_role} -> {new_role}')
    messages.success(request, f"Updated role for {member.username}.")
    return redirect('accounts:organization_detail', pk=org.pk)


@login_required
@require_POST
def organization_toggle_member_active_view(request: HttpRequest, pk, user_id) -> HttpResponse:
    org = get_object_or_404(Organization, pk=pk)
    if not request.user.can_manage_members(org):
        raise PermissionDenied("You do not have permission to manage members.")
    member = get_object_or_404(User, pk=user_id, organization=org)
    if member.pk == request.user.pk:
        messages.error(request, 'You cannot deactivate your own account here.')
        return redirect('accounts:organization_detail', pk=org.pk)
    if member.is_super_admin and not request.user.is_super_admin:
        raise PermissionDenied('Only a super admin can modify a super admin.')
    member.is_active = not member.is_active
    member.save(update_fields=['is_active', 'updated_at'])
    _log_membership(org, request.user, member, 'active_toggled', f'is_active={member.is_active}')
    messages.success(request, f"{'Activated' if member.is_active else 'Deactivated'} {member.username}.")
    return redirect('accounts:organization_detail', pk=org.pk)


@login_required
@require_POST
def organization_invite_member_view(request: HttpRequest, pk) -> HttpResponse:
    org = get_object_or_404(Organization, pk=pk)
    if not request.user.can_manage_members(org):
        raise PermissionDenied("You do not have permission to manage members.")
    email = (request.POST.get('email') or '').strip().lower()
    role = (request.POST.get('role') or User.Role.MEMBER).strip()
    allowed = {User.Role.ORGANIZATION_ADMIN, User.Role.MANAGER, User.Role.MEMBER}
    if role not in allowed:
        role = User.Role.MEMBER
    if not email:
        messages.error(request, 'Email is required.')
        return redirect('accounts:organization_detail', pk=org.pk)
    # Prevent duplicate pending invite
    existing = OrganizationInvitation.objects.filter(organization=org, email=email, status=OrganizationInvitation.Status.PENDING)
    for inv in existing:
        if inv.is_expired:
            inv.status = OrganizationInvitation.Status.EXPIRED
            inv.save(update_fields=['status'])
    if OrganizationInvitation.objects.filter(organization=org, email=email, status=OrganizationInvitation.Status.PENDING, expires_at__gt=timezone.now()).exists():
        messages.warning(request, 'A pending invitation already exists for this email.')
        return redirect('accounts:organization_detail', pk=org.pk)
    # If user already in org, block
    if User.objects.filter(email__iexact=email, organization=org).exists():
        messages.warning(request, 'This user is already a member of the organization.')
        return redirect('accounts:organization_detail', pk=org.pk)

    invite = OrganizationInvitation.objects.create(
        organization=org,
        email=email,
        role=role,
        token=secrets.token_urlsafe(32),
        invited_by=request.user,
        expires_at=timezone.now() + timedelta(days=7),
    )
    _log_membership(org, request.user, None, 'invited_member', f'{email} role={role}')
    try:
        _send_invitation_email(request, invite)
        messages.success(request, f'Invitation sent to {email}.')
    except Exception:
        invite_url = _build_invitation_accept_url(request, invite.token)
        messages.warning(
            request,
            f'Invitation created for {email}, but email delivery failed. Share the invite link manually: {invite_url}',
        )
    return redirect('accounts:organization_detail', pk=org.pk)


@login_required
@require_POST
def organization_revoke_invitation_view(request: HttpRequest, pk, invitation_id) -> HttpResponse:
    org = get_object_or_404(Organization, pk=pk)
    if not request.user.can_manage_members(org):
        raise PermissionDenied("You do not have permission to manage members.")
    invite = get_object_or_404(OrganizationInvitation, pk=invitation_id, organization=org)
    if invite.status == OrganizationInvitation.Status.PENDING:
        invite.status = OrganizationInvitation.Status.REVOKED
        invite.save(update_fields=['status'])
        _log_membership(org, request.user, None, 'invitation_revoked', invite.email)
        messages.success(request, 'Invitation revoked.')
    return redirect('accounts:organization_detail', pk=org.pk)


@require_http_methods(['GET', 'POST'])
def accept_invitation_view(request: HttpRequest, token: str) -> HttpResponse:
    token = (token or '').strip()
    invite = OrganizationInvitation.objects.select_related('organization', 'invited_by').filter(token=token).first()
    if invite is None:
        return render(
            request,
            'accounts/invitation_invalid.html',
            {'reason': 'invalid'},
            status=404,
        )

    # Handle non-pending/expired states with friendly pages.
    if invite.status == OrganizationInvitation.Status.ACCEPTED:
        return render(request, 'accounts/invitation_already_accepted.html', {'invitation': invite})
    if invite.status == OrganizationInvitation.Status.REVOKED:
        return render(request, 'accounts/invitation_revoked.html', {'invitation': invite})
    if invite.status == OrganizationInvitation.Status.EXPIRED or invite.is_expired:
        if invite.status == OrganizationInvitation.Status.PENDING and invite.is_expired:
            invite.status = OrganizationInvitation.Status.EXPIRED
            invite.save(update_fields=['status'])
        return render(request, 'accounts/invitation_expired.html', {'invitation': invite})

    # Pending and not expired.
    if not request.user.is_authenticated:
        accept_path = request.get_full_path()
        login_url = f"{reverse('accounts:login')}?{urlencode({'next': accept_path})}"
        register_url = f"{reverse('accounts:register')}?{urlencode({'next': accept_path})}"
        return render(
            request,
            'accounts/invitation_accept.html',
            {
                'invitation': invite,
                'login_continue_url': login_url,
                'register_continue_url': register_url,
                'requires_auth': True,
            },
        )

    # Authenticated: enforce email match (super admin may assist/testing exception kept).
    if request.user.email.lower() != invite.email.lower() and not request.user.is_super_admin:
        return render(request, 'accounts/invitation_email_mismatch.html', {'invitation': invite}, status=403)

    if request.method == 'POST':
        with transaction.atomic():
            locked_invite = (
                OrganizationInvitation.objects.select_for_update()
                .select_related('organization')
                .get(pk=invite.pk)
            )
            if locked_invite.status == OrganizationInvitation.Status.ACCEPTED:
                return render(request, 'accounts/invitation_already_accepted.html', {'invitation': locked_invite})
            if locked_invite.status == OrganizationInvitation.Status.REVOKED:
                return render(request, 'accounts/invitation_revoked.html', {'invitation': locked_invite})
            if locked_invite.status == OrganizationInvitation.Status.EXPIRED or locked_invite.is_expired:
                if locked_invite.status == OrganizationInvitation.Status.PENDING and locked_invite.is_expired:
                    locked_invite.status = OrganizationInvitation.Status.EXPIRED
                    locked_invite.save(update_fields=['status'])
                return render(request, 'accounts/invitation_expired.html', {'invitation': locked_invite})

            user = User.objects.select_for_update().get(pk=request.user.pk)
            # Re-check email match against locked/current records.
            if user.email.lower() != locked_invite.email.lower() and not user.is_super_admin:
                return render(request, 'accounts/invitation_email_mismatch.html', {'invitation': locked_invite}, status=403)

            if user.organization_id and user.organization_id != locked_invite.organization_id and not user.is_super_admin:
                messages.error(request, 'You already belong to a different organization. Leave your current organization before accepting this invitation.')
                return render(
                    request,
                    'accounts/invitation_accept.html',
                    {'invitation': locked_invite, 'organization_conflict': True},
                    status=400,
                )

            user.organization = locked_invite.organization
            if not user.is_super_admin:
                user.role = locked_invite.role
            user.save(update_fields=['organization', 'role', 'updated_at'])

            locked_invite.status = OrganizationInvitation.Status.ACCEPTED
            locked_invite.accepted_at = timezone.now()
            locked_invite.accepted_by = user
            locked_invite.save(update_fields=['status', 'accepted_at', 'accepted_by'])
            _log_membership(locked_invite.organization, user, user, 'invitation_accepted', locked_invite.email)

        messages.success(request, f'You joined {locked_invite.organization.name}.')
        return redirect('accounts:organization_detail', pk=locked_invite.organization_id)

    return render(request, 'accounts/invitation_accept.html', {'invitation': invite})
