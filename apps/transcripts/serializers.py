from __future__ import annotations

from rest_framework import serializers

from .models import Speaker, Transcript, TranscriptSegment, TranscriptionJob


class TranscriptionJobSerializer(serializers.ModelSerializer):
    meeting_title = serializers.CharField(source='meeting.title', read_only=True)
    audio_file_name = serializers.CharField(source='audio_file.original_name', read_only=True)

    class Meta:
        model = TranscriptionJob
        fields = [
            'id', 'organization', 'meeting', 'meeting_title', 'audio_file', 'audio_file_name',
            'requested_by', 'status', 'provider', 'model_name', 'language', 'detected_language',
            'duration_seconds', 'error_message', 'started_at', 'completed_at', 'created_at', 'updated_at',
        ]
        read_only_fields = fields


class SpeakerSerializer(serializers.ModelSerializer):
    participant_name = serializers.CharField(source='participant.name', read_only=True)

    class Meta:
        model = Speaker
        fields = ['id', 'transcript', 'label', 'display_name', 'participant', 'participant_name', 'created_at', 'updated_at']
        read_only_fields = ['id', 'transcript', 'label', 'created_at', 'updated_at']


class TranscriptSegmentSerializer(serializers.ModelSerializer):
    speaker_label_resolved = serializers.SerializerMethodField()

    class Meta:
        model = TranscriptSegment
        fields = [
            'id', 'transcript', 'speaker', 'speaker_label', 'speaker_label_resolved', 'index',
            'start_time', 'end_time', 'text', 'original_text', 'confidence', 'edited_at', 'edited_by',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'transcript', 'speaker_label_resolved', 'index', 'start_time', 'end_time', 'original_text', 'confidence', 'edited_at', 'edited_by', 'created_at', 'updated_at']

    def get_speaker_label_resolved(self, obj):
        if obj.speaker_id:
            return obj.speaker.resolved_name
        return obj.speaker_label or ''


class TranscriptSerializer(serializers.ModelSerializer):
    segments = TranscriptSegmentSerializer(many=True, read_only=True)
    speakers = SpeakerSerializer(many=True, read_only=True)
    meeting_title = serializers.CharField(source='meeting.title', read_only=True)

    class Meta:
        model = Transcript
        fields = [
            'id', 'job', 'organization', 'meeting', 'meeting_title', 'audio_file', 'full_text', 'original_full_text',
            'language', 'provider', 'model_name', 'has_timestamps', 'has_speaker_labels', 'diarization_available',
            'segments', 'speakers', 'created_at', 'updated_at',
        ]
        read_only_fields = fields
