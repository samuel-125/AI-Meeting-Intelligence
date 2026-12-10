from __future__ import annotations

import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone


class Notification(models.Model):
    class Type(models.TextChoices):
        TASK_ASSIGNED = 'task_assigned', 'Task assigned'
        TASK_REASSIGNED = 'task_reassigned', 'Task reassigned'
        TASK_DUE_SOON = 'task_due_soon', 'Task due soon'
        TASK_OVERDUE = 'task_overdue', 'Task overdue'
        TASK_COMPLETED = 'task_completed', 'Task completed'
        TASK_COMMENT = 'task_comment', 'Task comment'
        MEETING_CREATED = 'meeting_created', 'Meeting created'
        MEETING_UPDATED = 'meeting_updated', 'Meeting updated'
        MEETING_REMINDER = 'meeting_reminder', 'Meeting reminder'
        SYSTEM = 'system', 'System'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('accounts.Organization', on_delete=models.CASCADE, related_name='notifications')
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='triggered_notifications')
    title = models.CharField(max_length=255)
    message = models.TextField(blank=True)
    notification_type = models.CharField(max_length=40, choices=Type.choices, default=Type.SYSTEM)
    meeting = models.ForeignKey('meetings.Meeting', on_delete=models.CASCADE, null=True, blank=True, related_name='notifications')
    task = models.ForeignKey('tasks.Task', on_delete=models.CASCADE, null=True, blank=True, related_name='notifications')
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    scheduled_for = models.DateTimeField(null=True, blank=True)
    dedupe_key = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read', 'created_at'], name='notif_recipient_read_idx'),
            models.Index(fields=['organization', 'created_at'], name='notif_org_created_idx'),
            models.Index(fields=['notification_type', 'created_at'], name='notif_type_created_idx'),
        ]
        constraints = [
            models.UniqueConstraint(fields=['recipient', 'dedupe_key'], condition=~models.Q(dedupe_key=''), name='uniq_notification_dedupe_recipient'),
        ]

    def __str__(self):
        return f'{self.notification_type}: {self.title}'

    def mark_read(self):
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=['is_read', 'read_at'])
