from __future__ import annotations

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm, SetPasswordForm, UserCreationForm
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.text import slugify

from .models import Organization

User = get_user_model()


class BootstrapFormMixin:
    """Apply Bootstrap classes to form fields."""

    def _bootstrapify(self):
        for name, field in self.fields.items():
            widget = field.widget
            existing = widget.attrs.get("class", "")
            if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect)):
                classes = "form-check-input"
            elif isinstance(widget, forms.Select):
                classes = "form-select"
            else:
                classes = "form-control"
            widget.attrs["class"] = f"{existing} {classes}".strip()
            if not widget.attrs.get("placeholder") and field.label:
                widget.attrs.setdefault("placeholder", field.label)


class UserRegistrationForm(BootstrapFormMixin, UserCreationForm):
    create_organization = forms.BooleanField(
        required=False,
        initial=False,
        label="Create a new organization",
        help_text="Check this if you are setting up a new organization workspace.",
    )
    organization_name = forms.CharField(
        max_length=255,
        required=False,
        label="Organization name",
        help_text="Required when creating a new organization.",
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = (
            "username",
            "email",
            "first_name",
            "last_name",
            "job_title",
            "create_organization",
            "organization_name",
            "password1",
            "password2",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].required = True
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        self._bootstrapify()
        self.fields["create_organization"].widget.attrs["class"] = "form-check-input"

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if not email:
            raise ValidationError("Email is required.")
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def clean(self):
        cleaned = super().clean()
        create_org = cleaned.get("create_organization")
        org_name = (cleaned.get("organization_name") or "").strip()
        if create_org and not org_name:
            self.add_error("organization_name", "Organization name is required when creating an organization.")
        if org_name and not create_org:
            cleaned["create_organization"] = True
            create_org = True
        if create_org and org_name:
            if Organization.objects.filter(name__iexact=org_name).exists():
                self.add_error("organization_name", "An organization with this name already exists.")
            slug = slugify(org_name)
            if slug and Organization.objects.filter(slug=slug).exists():
                self.add_error("organization_name", "An organization with a similar name already exists.")
        cleaned["organization_name"] = org_name
        return cleaned

    @transaction.atomic
    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"].lower()
        user.first_name = self.cleaned_data.get("first_name", "").strip()
        user.last_name = self.cleaned_data.get("last_name", "").strip()
        user.job_title = self.cleaned_data.get("job_title", "").strip()
        user.is_active = False  # requires activation
        user.is_email_verified = False
        user.role = User.Role.MEMBER

        org = None
        if self.cleaned_data.get("create_organization"):
            org_name = self.cleaned_data["organization_name"].strip()
            org = Organization.objects.create(name=org_name, slug=slugify(org_name))
            user.organization = org
            user.role = User.Role.ORGANIZATION_ADMIN

        if commit:
            user.save()
        self.created_organization = org
        return user


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._bootstrapify()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_email_verified and not user.is_superuser:
            # Allow login but we surface verification state in UI; do not hard-block here
            # to avoid lockout during local console-email workflows.
            return


class ProfileForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "job_title", "phone_number", "avatar"]
        widgets = {
            "avatar": forms.ClearableFileInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].required = True
        self._bootstrapify()
        # avatar uses file input class from widget
        self.fields["avatar"].widget.attrs["class"] = "form-control"

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        qs = User.objects.filter(email__iexact=email)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if not email:
            raise ValidationError("Email is required.")
        if qs.exists():
            raise ValidationError("Another account already uses this email.")
        return email


class OrganizationForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Organization
        fields = ["name", "description", "is_active"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._bootstrapify()
        self.fields["is_active"].widget.attrs["class"] = "form-check-input"

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        qs = Organization.objects.filter(name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if not name:
            raise ValidationError("Organization name is required.")
        if qs.exists():
            raise ValidationError("An organization with this name already exists.")
        return name


class MemberAssignmentForm(BootstrapFormMixin, forms.Form):
    username = forms.CharField(max_length=150, label="Username")
    role = forms.ChoiceField(choices=[])

    def __init__(self, *args, organization: Organization | None = None, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.organization = organization
        self.actor = actor
        allowed = [
            (User.Role.MEMBER, "Member"),
            (User.Role.MANAGER, "Manager"),
            (User.Role.ORGANIZATION_ADMIN, "Organization Admin"),
        ]
        if actor and actor.is_super_admin:
            allowed.insert(0, (User.Role.SUPER_ADMIN, "Super Admin"))
        self.fields["role"].choices = allowed
        self._bootstrapify()

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip()
        try:
            user = User.objects.get(username__iexact=username)
        except User.DoesNotExist as exc:
            raise ValidationError("No user found with that username.") from exc
        if user.is_super_admin and not (self.actor and self.actor.is_super_admin):
            raise ValidationError("Only a super admin can manage a super admin account.")
        if user.organization_id and self.organization and user.organization_id != self.organization.id:
            raise ValidationError("This user already belongs to another organization.")
        self.user_obj = user
        return username

    def clean(self):
        cleaned = super().clean()
        user = getattr(self, "user_obj", None)
        role = cleaned.get("role")
        if user and role == User.Role.SUPER_ADMIN and not (self.actor and self.actor.is_super_admin):
            self.add_error("role", "Only a super admin can assign the Super Admin role.")
        return cleaned

    def save(self):
        user = self.user_obj
        user.organization = self.organization
        user.role = self.cleaned_data["role"]
        if user.role == User.Role.SUPER_ADMIN:
            user.is_staff = True
            user.is_superuser = True
        user.save()
        return user


class BootstrapPasswordResetForm(BootstrapFormMixin, PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._bootstrapify()


class BootstrapSetPasswordForm(BootstrapFormMixin, SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._bootstrapify()
