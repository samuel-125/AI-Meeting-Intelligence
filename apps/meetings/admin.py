from django.contrib import admin

from .models import Meeting, MeetingFile, MeetingParticipant


@admin.register(Meeting)
class MeetingAdmin(admin.ModelAdmin):
    list_display = ("title", "organization", "meeting_date", "start_time", "status", "created_by")
    list_filter = ("status", "organization")
    search_fields = ("title", "description", "location")


@admin.register(MeetingParticipant)
class MeetingParticipantAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "meeting", "role_title")
    search_fields = ("name", "email")


@admin.register(MeetingFile)
class MeetingFileAdmin(admin.ModelAdmin):
    list_display = ("original_name", "file_type", "meeting", "organization", "uploaded_by", "created_at")
    list_filter = ("file_type",)
    search_fields = ("original_name",)
