from __future__ import annotations

from django.utils.text import get_valid_filename
from rest_framework import serializers

from .models import Meeting, MeetingFile, MeetingParticipant
from .validators import validate_audio_upload, validate_transcript_upload


class MeetingParticipantSerializer(serializers.ModelSerializer):
    class Meta:
        model = MeetingParticipant
        fields = ["id", "meeting", "name", "email", "role_title", "added_by", "created_at"]
        read_only_fields = ["id", "meeting", "added_by", "created_at"]

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("Participant name is required.")
        return value

    def validate_email(self, value):
        return (value or "").strip().lower()


class MeetingFileSerializer(serializers.ModelSerializer):
    size_display = serializers.CharField(read_only=True)
    uploaded_by_name = serializers.CharField(source="uploaded_by.username", read_only=True)

    class Meta:
        model = MeetingFile
        fields = [
            "id", "meeting", "organization", "uploaded_by", "uploaded_by_name",
            "file", "original_name", "file_type", "content_type", "size_bytes", "size_display", "created_at",
        ]
        read_only_fields = [
            "id", "meeting", "organization", "uploaded_by", "uploaded_by_name",
            "original_name", "content_type", "size_bytes", "size_display", "created_at", "file",
        ]


class MeetingFileUploadSerializer(serializers.Serializer):
    file_type = serializers.ChoiceField(choices=MeetingFile.FileType.choices)
    file = serializers.FileField()

    def validate(self, attrs):
        uploaded = attrs["file"]
        file_type = attrs["file_type"]
        if file_type == MeetingFile.FileType.AUDIO:
            validate_audio_upload(uploaded)
        else:
            validate_transcript_upload(uploaded)
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        meeting = self.context["meeting"]
        uploaded = validated_data["file"]
        return MeetingFile.objects.create(
            meeting=meeting,
            organization=meeting.organization,
            uploaded_by=request.user,
            file=uploaded,
            original_name=get_valid_filename(uploaded.name or "upload")[:255],
            file_type=validated_data["file_type"],
            content_type=(getattr(uploaded, "content_type", "") or "")[:150],
            size_bytes=uploaded.size,
        )


class MeetingSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.username", read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    participant_count = serializers.IntegerField(source="participants.count", read_only=True)
    file_count = serializers.IntegerField(source="files.count", read_only=True)

    class Meta:
        model = Meeting
        fields = [
            "id", "organization", "organization_name", "title", "description",
            "meeting_date", "start_time", "end_time", "location", "status",
            "created_by", "created_by_name", "participant_count", "file_count",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "organization", "created_by", "created_by_name", "organization_name", "created_at", "updated_at"]

    def validate(self, attrs):
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_time": "End time must be after or equal to start time."})
        return attrs
