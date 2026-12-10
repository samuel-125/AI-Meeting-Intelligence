from django.contrib import admin

from .models import Speaker, Transcript, TranscriptSegment, TranscriptionJob


@admin.register(TranscriptionJob)
class TranscriptionJobAdmin(admin.ModelAdmin):
    list_display = ("id", "meeting", "audio_file", "status", "provider", "created_at")
    list_filter = ("status", "provider")


@admin.register(Transcript)
class TranscriptAdmin(admin.ModelAdmin):
    list_display = ("id", "meeting", "provider", "language", "has_speaker_labels", "created_at")


@admin.register(Speaker)
class SpeakerAdmin(admin.ModelAdmin):
    list_display = ("label", "display_name", "transcript", "participant")


@admin.register(TranscriptSegment)
class TranscriptSegmentAdmin(admin.ModelAdmin):
    list_display = ("transcript", "index", "speaker_label", "start_time", "end_time")
