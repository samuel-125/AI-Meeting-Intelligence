from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import CustomUser, Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    model = CustomUser
    list_display = ("username", "email", "organization", "role", "is_staff", "is_active")
    list_filter = ("role", "is_staff", "is_active", "organization")
    search_fields = ("username", "email", "first_name", "last_name")
    fieldsets = UserAdmin.fieldsets + (
        (
            "Profile",
            {
                "fields": (
                    "organization",
                    "role",
                    "job_title",
                    "phone_number",
                    "avatar",
                    "is_email_verified",
                )
            },
        ),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            "Profile",
            {
                "fields": (
                    "organization",
                    "role",
                    "job_title",
                    "phone_number",
                )
            },
        ),
    )
