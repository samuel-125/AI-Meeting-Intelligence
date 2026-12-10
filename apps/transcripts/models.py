
from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class TranscriptionJob(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PROCESSING = 'processing', 'Processing'
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        'accounts.Organization', on_delete=models.CASCADE, related_name='transcription_jobs'
    )
    meeting = models.ForeignKey(
        'meetings.Meeting', on_delete=models.CASCADE, related_name='transcription_jobs'
    )
    audio_file = models.ForeignKey(
        'meetings.MeetingFile', on_delete=models.PROTECT, related_name='transcription_jobs'
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='requested_transcription_jobs'
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    provider = models.CharField(max_length=50, blank=True)
    model_name = models.CharField(max_length=100, blank=True)
    language = models.CharField(max_length=50, blank=True)
    detected_language = models.CharField(max_length=50, blank=True)
    duration_seconds = models.FloatField(null=True, blank=True)
    error_message = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['organization', 'status'], name='tjob_org_status_idx'),
            models.Index(fields=['meeting', 'created_at'], name='tjob_meeting_created_idx'),
            models.Index(fields=['status', 'created_at'], name='tjob_status_created_idx'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['audio_file'],
                condition=models.Q(status__in=['pending', 'processing']),
                name='uniq_active_transcription_job_per_audio',
            ),
        ]

    def __str__(self) -> str:
        return f'TranscriptionJob({self.id}) {self.status}'

    def mark_processing(self):
        self.status = self.Status.PROCESSING
        self.started_at = timezone.now()
        self.error_message = ''
        self.save(update_fields=['status', 'started_at', 'error_message', 'updated_at'])

    def mark_completed(self):
        self.status = self.Status.COMPLETED
        self.completed_at = timezone.now()
        self.save(update_fields=['status', 'completed_at', 'updated_at'])

    def mark_failed(self, message: str):
        self.status = self.Status.FAILED
        self.error_message = (message or 'Unknown error')[:4000]
        self.completed_at = timezone.now()
        self.save(update_fields=['status', 'error_message', 'completed_at', 'updated_at'])


class Transcript(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.OneToOneField(TranscriptionJob, on_delete=models.CASCADE, related_name='transcript')
    organization = models.ForeignKey('accounts.Organization', on_delete=models.CASCADE, related_name='transcripts')
    meeting = models.ForeignKey('meetings.Meeting', on_delete=models.CASCADE, related_name='transcripts')
    audio_file = models.ForeignKey('meetings.MeetingFile', on_delete=models.PROTECT, related_name='transcripts')
    full_text = models.TextField(blank=True)
    original_full_text = models.TextField(blank=True)
    language = models.CharField(max_length=50, blank=True)
    provider = models.CharField(max_length=50, blank=True)
    model_name = models.CharField(max_length=100, blank=True)
    has_timestamps = models.BooleanField(default=False)
    has_speaker_labels = models.BooleanField(default=False)
    diarization_available = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['organization', 'created_at'], name='transcript_org_created_idx'),
            models.Index(fields=['meeting', 'created_at'], name='transcript_meeting_created_idx'),
        ]

    def __str__(self) -> str:
        return f'Transcript({self.meeting_id})'


class Speaker(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transcript = models.ForeignKey(Transcript, on_delete=models.CASCADE, related_name='speakers')
    label = models.CharField(max_length=50)  # e.g. SPEAKER_00
    display_name = models.CharField(max_length=255, blank=True)
    participant = models.ForeignKey(
        'meetings.MeetingParticipant', on_delete=models.SET_NULL, null=True, blank=True, related_name='speaker_mappings'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['label']
        constraints = [
            models.UniqueConstraint(fields=['transcript', 'label'], name='uniq_speaker_label_per_transcript'),
        ]
        indexes = [
            models.Index(fields=['transcript', 'label'], name='speaker_transcript_label_idx'),
        ]

    def __str__(self) -> str:
        return self.display_name or self.label

    @property
    def resolved_name(self) -> str:
        if self.display_name:
            return self.display_name
        if self.participant_id:
            return self.participant.name
        return self.label


class TranscriptSegment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transcript = models.ForeignKey(Transcript, on_delete=models.CASCADE, related_name='segments')
    speaker = models.ForeignKey(Speaker, on_delete=models.SET_NULL, null=True, blank=True, related_name='segments')
    speaker_label = models.CharField(max_length=50, blank=True)
    index = models.PositiveIntegerField(default=0)
    start_time = models.FloatField(null=True, blank=True)  # seconds
    end_time = models.FloatField(null=True, blank=True)
    text = models.TextField()
    original_text = models.TextField(blank=True)
    confidence = models.FloatField(null=True, blank=True)
    edited_at = models.DateTimeField(null=True, blank=True)
    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='edited_transcript_segments'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['index', 'start_time']
        indexes = [
            models.Index(fields=['transcript', 'index'], name='tseg_transcript_index_idx'),
            models.Index(fields=['transcript', 'speaker'], name='tseg_transcript_speaker_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(start_time__isnull=True) | models.Q(end_time__isnull=True) | models.Q(end_time__gte=models.F('start_time'))
                ),
                name='tseg_end_after_start',
            ),
        ]

    def __str__(self) -> str:
        return f'Segment {self.index}'

    @property
    def start_display(self) -> str:
        return _format_seconds(self.start_time)

    @property
    def end_display(self) -> str:
        return _format_seconds(self.end_time)


def _format_seconds(value):
    if value is None:
        return ''
    total = max(0, int(value))
    hours, rem = divmod(total, 3600)
    minutes, seconds = divmod(rem, 60)
    if hours:
        return f'{hours:02d}:{minutes:02d}:{seconds:02d}'
    return f'{minutes:02d}:{seconds:02d}'
