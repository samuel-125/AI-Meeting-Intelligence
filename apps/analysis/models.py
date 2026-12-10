
from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class MeetingAnalysis(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PROCESSING = 'processing', 'Processing'
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('accounts.Organization', on_delete=models.CASCADE, related_name='meeting_analyses')
    meeting = models.ForeignKey('meetings.Meeting', on_delete=models.CASCADE, related_name='analyses')
    transcript = models.ForeignKey('transcripts.Transcript', on_delete=models.CASCADE, related_name='analyses')
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='requested_analyses')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    provider = models.CharField(max_length=50, blank=True)
    model_name = models.CharField(max_length=100, blank=True)
    prompt_version = models.CharField(max_length=50, default='v1')
    error_message = models.TextField(blank=True)
    raw_response = models.JSONField(null=True, blank=True)
    validated_output = models.JSONField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['organization', 'status'], name='analysis_org_status_idx'),
            models.Index(fields=['meeting', 'created_at'], name='analysis_meeting_created_idx'),
            models.Index(fields=['transcript', 'created_at'], name='analysis_transcript_idx'),
        ]
        constraints = [
            models.UniqueConstraint(fields=['transcript'], condition=models.Q(status__in=['pending', 'processing']), name='uniq_active_analysis_per_transcript'),
        ]

    def __str__(self):
        return f'Analysis({self.id}) {self.status}'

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


class MeetingSummary(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    analysis = models.OneToOneField(MeetingAnalysis, on_delete=models.CASCADE, related_name='summary')
    organization = models.ForeignKey('accounts.Organization', on_delete=models.CASCADE, related_name='meeting_summaries')
    meeting = models.ForeignKey('meetings.Meeting', on_delete=models.CASCADE, related_name='summaries')
    transcript = models.ForeignKey('transcripts.Transcript', on_delete=models.CASCADE, related_name='summaries')
    executive_summary = models.TextField()
    topics = models.JSONField(default=list, blank=True)
    key_points = models.JSONField(default=list, blank=True)
    decisions_overview = models.TextField(blank=True)
    action_items_overview = models.TextField(blank=True)
    unresolved_questions = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']


class MeetingDecision(models.Model):
    class Status(models.TextChoices):
        PROPOSED = 'proposed', 'Proposed'
        CONFIRMED = 'confirmed', 'Confirmed'
        REJECTED = 'rejected', 'Rejected'
        DEFERRED = 'deferred', 'Deferred'
        NEEDS_REVIEW = 'needs_review', 'Needs review'

    class ReviewStatus(models.TextChoices):
        PENDING_REVIEW = 'pending_review', 'Pending review'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    analysis = models.ForeignKey(MeetingAnalysis, on_delete=models.CASCADE, related_name='decisions')
    organization = models.ForeignKey('accounts.Organization', on_delete=models.CASCADE, related_name='meeting_decisions')
    meeting = models.ForeignKey('meetings.Meeting', on_delete=models.CASCADE, related_name='decisions')
    transcript = models.ForeignKey('transcripts.Transcript', on_delete=models.CASCADE, related_name='decisions')
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROPOSED)
    responsible_person = models.CharField(max_length=255, blank=True)
    speaker_label = models.CharField(max_length=50, blank=True)
    confidence = models.FloatField(null=True, blank=True)
    needs_review = models.BooleanField(default=True)
    review_status = models.CharField(max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.PENDING_REVIEW)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_decisions')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['meeting', 'status'], name='decision_meeting_status_idx')]


class MeetingActionItem(models.Model):
    class Priority(models.TextChoices):
        LOW = 'low', 'Low'
        MEDIUM = 'medium', 'Medium'
        HIGH = 'high', 'High'
        URGENT = 'urgent', 'Urgent'
        UNSPECIFIED = 'unspecified', 'Not specified'

    class Status(models.TextChoices):
        PENDING_REVIEW = 'pending_review', 'Pending review'
        APPROVED = 'approved', 'Approved'
        IN_PROGRESS = 'in_progress', 'In progress'
        COMPLETED = 'completed', 'Completed'
        CANCELLED = 'cancelled', 'Cancelled'

    class ReviewStatus(models.TextChoices):
        PENDING_REVIEW = 'pending_review', 'Pending review'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    analysis = models.ForeignKey(MeetingAnalysis, on_delete=models.CASCADE, related_name='action_items')
    organization = models.ForeignKey('accounts.Organization', on_delete=models.CASCADE, related_name='meeting_action_items')
    meeting = models.ForeignKey('meetings.Meeting', on_delete=models.CASCADE, related_name='action_items')
    transcript = models.ForeignKey('transcripts.Transcript', on_delete=models.CASCADE, related_name='action_items')
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    owner_name = models.CharField(max_length=255, blank=True)
    owner_participant = models.ForeignKey('meetings.MeetingParticipant', on_delete=models.SET_NULL, null=True, blank=True, related_name='action_items')
    owner_uncertain = models.BooleanField(default=False)
    due_date = models.DateField(null=True, blank=True)
    due_date_text = models.CharField(max_length=255, blank=True)
    priority = models.CharField(max_length=20, choices=Priority.choices, default=Priority.UNSPECIFIED)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING_REVIEW)
    speaker_label = models.CharField(max_length=50, blank=True)
    confidence = models.FloatField(null=True, blank=True)
    needs_review = models.BooleanField(default=True)
    review_status = models.CharField(max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.PENDING_REVIEW)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_action_items')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['meeting', 'status'], name='action_meeting_status_idx')]

    @property
    def owner_display(self):
        if self.owner_participant_id:
            return self.owner_participant.name
        return self.owner_name or 'Unassigned'

    @property
    def due_display(self):
        if self.due_date:
            return self.due_date.isoformat()
        return self.due_date_text or 'Not specified'


class AnalysisEvidence(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    analysis = models.ForeignKey(MeetingAnalysis, on_delete=models.CASCADE, related_name='evidence')
    decision = models.ForeignKey(MeetingDecision, on_delete=models.CASCADE, null=True, blank=True, related_name='evidence')
    action_item = models.ForeignKey(MeetingActionItem, on_delete=models.CASCADE, null=True, blank=True, related_name='evidence')
    segment = models.ForeignKey('transcripts.TranscriptSegment', on_delete=models.SET_NULL, null=True, blank=True, related_name='analysis_evidence')
    quote = models.TextField(blank=True)
    start_time = models.FloatField(null=True, blank=True)
    end_time = models.FloatField(null=True, blank=True)
    speaker_label = models.CharField(max_length=50, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['start_time', 'created_at']
        indexes = [models.Index(fields=['analysis', 'created_at'], name='evidence_analysis_idx')]

    @property
    def timestamp_display(self):
        def fmt(v):
            if v is None:
                return ''
            total = max(0, int(v))
            h, rem = divmod(total, 3600)
            m, s = divmod(rem, 60)
            return f'{h:02d}:{m:02d}:{s:02d}' if h else f'{m:02d}:{s:02d}'
        if self.start_time is None and self.end_time is None:
            return ''
        if self.end_time is None:
            return fmt(self.start_time)
        return f"{fmt(self.start_time)} - {fmt(self.end_time)}"
