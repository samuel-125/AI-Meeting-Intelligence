from __future__ import annotations

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.meetings.models import Meeting, MeetingFile, MeetingParticipant
from .models import Speaker, Transcript, TranscriptSegment, TranscriptionJob
from .serializers import SpeakerSerializer, TranscriptSegmentSerializer, TranscriptSerializer, TranscriptionJobSerializer
from .services import TranscriptionError, create_transcription_job, retry_transcription_job


def scoped_meetings(user):
    qs = Meeting.objects.all()
    if user.is_super_admin:
        return qs
    if not user.organization_id:
        return qs.none()
    return qs.filter(organization_id=user.organization_id)


def scoped_jobs(user):
    qs = TranscriptionJob.objects.select_related('meeting', 'audio_file')
    if user.is_super_admin:
        return qs
    if not user.organization_id:
        return qs.none()
    return qs.filter(organization_id=user.organization_id)


def can_manage(user, meeting):
    if user.is_super_admin:
        return True
    return user.organization_id == meeting.organization_id and (getattr(user, 'is_org_manager', False) or meeting.created_by_id == user.id)


class StartTranscriptionAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, meeting_id):
        meeting = get_object_or_404(scoped_meetings(request.user), pk=meeting_id)
        if not can_manage(request.user, meeting):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
        audio_file_id = request.data.get('audio_file')
        language = (request.data.get('language') or '').strip()
        audio_file = get_object_or_404(MeetingFile, pk=audio_file_id, meeting=meeting, file_type=MeetingFile.FileType.AUDIO)
        try:
            job = create_transcription_job(meeting=meeting, audio_file=audio_file, requested_by=request.user, language=language)
        except TranscriptionError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        # Kick off background process best-effort
        from .views import _kickoff_worker
        if job.status == TranscriptionJob.Status.PENDING:
            _kickoff_worker(job.id)
        return Response(TranscriptionJobSerializer(job).data, status=status.HTTP_201_CREATED)


class JobDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, job_id):
        job = get_object_or_404(scoped_jobs(request.user), pk=job_id)
        return Response(TranscriptionJobSerializer(job).data)


class JobRetryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, job_id):
        job = get_object_or_404(scoped_jobs(request.user), pk=job_id)
        if not can_manage(request.user, job.meeting):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
        try:
            new_job = retry_transcription_job(job, requested_by=request.user)
        except TranscriptionError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        from .views import _kickoff_worker
        _kickoff_worker(new_job.id)
        return Response(TranscriptionJobSerializer(new_job).data, status=status.HTTP_201_CREATED)


class TranscriptDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, transcript_id):
        qs = Transcript.objects.all()
        if not request.user.is_super_admin:
            qs = qs.filter(organization_id=request.user.organization_id)
        transcript = get_object_or_404(qs.prefetch_related('segments__speaker', 'speakers__participant'), pk=transcript_id)
        return Response(TranscriptSerializer(transcript).data)


class TranscriptSegmentsAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, transcript_id):
        qs = Transcript.objects.all()
        if not request.user.is_super_admin:
            qs = qs.filter(organization_id=request.user.organization_id)
        transcript = get_object_or_404(qs, pk=transcript_id)
        segments = transcript.segments.select_related('speaker', 'speaker__participant').all()
        return Response(TranscriptSegmentSerializer(segments, many=True).data)


class SegmentUpdateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, segment_id):
        qs = TranscriptSegment.objects.select_related('transcript', 'transcript__meeting', 'speaker')
        if not request.user.is_super_admin:
            qs = qs.filter(transcript__organization_id=request.user.organization_id)
        segment = get_object_or_404(qs, pk=segment_id)
        meeting = segment.transcript.meeting
        if not can_manage(request.user, meeting):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)

        changed = False
        if 'text' in request.data:
            new_text = (request.data.get('text') or '').strip()
            if not new_text:
                return Response({'text': ['Text cannot be empty.']}, status=status.HTTP_400_BAD_REQUEST)
            if new_text != segment.text:
                segment.text = new_text
                segment.edited_at = timezone.now()
                segment.edited_by = request.user
                changed = True

        if 'speaker' in request.data:
            speaker_id = request.data.get('speaker')
            if speaker_id in (None, '', '__none__'):
                segment.speaker = None
                segment.speaker_label = ''
                changed = True
            else:
                speaker = get_object_or_404(Speaker, pk=speaker_id, transcript=segment.transcript)
                segment.speaker = speaker
                segment.speaker_label = speaker.label
                changed = True

        if changed:
            segment.save()
            transcript = segment.transcript
            transcript.full_text = '\n'.join(s.text for s in transcript.segments.order_by('index'))
            transcript.save(update_fields=['full_text', 'updated_at'])

        return Response(TranscriptSegmentSerializer(segment).data)


class TranscriptSpeakersAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, transcript_id):
        qs = Transcript.objects.all()
        if not request.user.is_super_admin:
            qs = qs.filter(organization_id=request.user.organization_id)
        transcript = get_object_or_404(qs, pk=transcript_id)
        speakers = transcript.speakers.select_related('participant').all()
        return Response(SpeakerSerializer(speakers, many=True).data)


class SpeakerUpdateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, speaker_id):
        qs = Speaker.objects.select_related('transcript', 'transcript__meeting')
        if not request.user.is_super_admin:
            qs = qs.filter(transcript__organization_id=request.user.organization_id)
        speaker = get_object_or_404(qs, pk=speaker_id)
        if not can_manage(request.user, speaker.transcript.meeting):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)

        if 'display_name' in request.data:
            speaker.display_name = (request.data.get('display_name') or '').strip()
        if 'participant' in request.data:
            participant_id = request.data.get('participant')
            if participant_id in (None, ''):
                speaker.participant = None
            else:
                participant = get_object_or_404(MeetingParticipant, pk=participant_id, meeting=speaker.transcript.meeting)
                speaker.participant = participant
        speaker.save()
        return Response(SpeakerSerializer(speaker).data)
