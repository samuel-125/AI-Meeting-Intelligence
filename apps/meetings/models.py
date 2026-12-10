from __future__ import annotations

import uuid
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


def meeting_upload_to(instance: "MeetingFile", filename: str) -> str:
    """Store uploads under a deterministic, non-user-controlled path."""
    ext = Path(filename).suffix.lower()[:10]
    meeting_id = instance.meeting_id or "unassigned"
    return f"meeting_files/{meeting_id}/{uuid.uuid4().hex}{ext}"


class Meeting(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        IN_PROGRESS = "in_progress", "In Progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "accounts.Organization",
        on_delete=models.CASCADE,
        related_name="meetings",
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    meeting_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField(null=True, blank=True)
    location = models.CharField(max_length=255, blank=True, help_text="Physical location or meeting platform/link.")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_meetings",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-meeting_date", "-start_time", "-created_at"]
        indexes = [
            models.Index(fields=["organization", "meeting_date"], name="meeting_org_date_idx"),
            models.Index(fields=["organization", "status"], name="meeting_org_status_idx"),
            models.Index(fields=["created_by"], name="meeting_created_by_idx"),
            models.Index(fields=["title"], name="meeting_title_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(end_time__isnull=True) | models.Q(end_time__gte=models.F("start_time"))
                ),
                name="meeting_end_after_start",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def clean(self):
        super().clean()
        if self.end_time and self.start_time and self.end_time < self.start_time:
            raise ValidationError({"end_time": "End time must be after or equal to start time."})

    @property
    def is_past(self) -> bool:
        return self.meeting_date < timezone.localdate()

    @property
    def participant_count(self) -> int:
        return self.participants.count()

    @property
    def file_count(self) -> int:
        return self.files.count()


class MeetingParticipant(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="participants")
    name = models.CharField(max_length=255)
    email = models.EmailField(blank=True)
    role_title = models.CharField(max_length=150, blank=True)
    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="added_meeting_participants",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "email"]
        indexes = [
            models.Index(fields=["meeting", "name"], name="participant_meeting_name_idx"),
            models.Index(fields=["email"], name="participant_email_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["meeting", "email"],
                condition=~models.Q(email=""),
                name="uniq_participant_meeting_email",
            ),
            models.UniqueConstraint(
                fields=["meeting", "name", "email"],
                name="uniq_participant_meeting_name_email",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.meeting_id})"

    def clean(self):
        super().clean()
        self.name = (self.name or "").strip()
        self.email = (self.email or "").strip().lower()
        if not self.name:
            raise ValidationError({"name": "Participant name is required."})

    def save(self, *args, **kwargs):
        self.name = (self.name or "").strip()
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)


class MeetingFile(models.Model):
    class FileType(models.TextChoices):
        AUDIO = "audio", "Audio"
        TRANSCRIPT = "transcript", "Transcript"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="files")
    organization = models.ForeignKey(
        "accounts.Organization",
        on_delete=models.CASCADE,
        related_name="meeting_files",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_meeting_files",
    )
    file = models.FileField(upload_to=meeting_upload_to, max_length=500)
    original_name = models.CharField(max_length=255)
    file_type = models.CharField(max_length=20, choices=FileType.choices)
    content_type = models.CharField(max_length=150, blank=True)
    size_bytes = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["meeting", "file_type"], name="meetingfile_meeting_type_idx"),
            models.Index(fields=["organization"], name="meetingfile_org_idx"),
            models.Index(fields=["uploaded_by"], name="meetingfile_uploader_idx"),
        ]

    def __str__(self) -> str:
        return self.original_name

    @property
    def extension(self) -> str:
        return Path(self.original_name).suffix.lower()

    @property
    def size_display(self) -> str:
        size = float(self.size_bytes)
        for unit in ["B", "KB", "MB", "GB"]:
            if size < 1024 or unit == "GB":
                return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
            size /= 1024
        return f"{size:.1f} GB"
