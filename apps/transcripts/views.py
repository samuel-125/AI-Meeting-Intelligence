
from __future__ import annotations

import subprocess
import sys

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.meetings.models import Meeting, MeetingFile
from .forms import SegmentEditForm, SpeakerAssignmentForm, StartTranscriptionForm
from .models import Speaker, Transcript, TranscriptSegment, TranscriptionJob
from .services import TranscriptionError, create_transcription_job, retry_transcription_job


def _scoped_meetings(user):
    qs = Meeting.objects.select_related('organization')
    if user.is_super_admin:
        return qs
    if not user.organization_id:
        return qs.none()
    return qs.filter(organization_id=user.organization_id)


def _get_meeting(request: HttpRequest, meeting_id):
    return get_object_or_404(_scoped_meetings(request.user), pk=meeting_id)


def _can_manage(user, meeting: Meeting) -> bool:
    if user.is_super_admin:
        return True
    if meeting.organization_id != user.organization_id:
        return False
    return getattr(user, 'is_org_manager', False) or meeting.created_by_id == user.id


def _require_manage(request: HttpRequest, meeting: Meeting):
    if not _can_manage(request.user, meeting):
        raise PermissionDenied('You do not have permission to manage transcriptions for this meeting.')


def _scoped_jobs(user):
    qs = TranscriptionJob.objects.select_related('meeting', 'audio_file', 'organization', 'requested_by')
    if user.is_super_admin:
        return qs
    if not user.organization_id:
        return qs.none()
    return qs.filter(organization_id=user.organization_id)


def _kickoff_worker(job_id):
    """Launch background processing in a separate process (non-blocking)."""
    try:
        python = sys.executable
        manage_py = settings.BASE_DIR / 'manage.py'
        subprocess.Popen(
            [python, str(manage_py), 'process_transcriptions', '--job-id', str(job_id)],
            cwd=str(settings.BASE_DIR),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
    except Exception:
        # Job remains pending; worker command can process it.
        pass


@login_required
@require_http_methods(['GET', 'POST'])
def meeting_transcription_view(request: HttpRequest, meeting_id) -> HttpResponse:
    meeting = _get_meeting(request, meeting_id)
    form = StartTranscriptionForm(request.POST or None, meeting=meeting)
    can_manage = _can_manage(request.user, meeting)

    if request.method == 'POST':
        _require_manage(request, meeting)
        if form.is_valid():
            audio_file = form.cleaned_data['audio_file']
            language = form.cleaned_data.get('language', '')
            try:
                job = create_transcription_job(
                    meeting=meeting,
                    audio_file=audio_file,
                    requested_by=request.user,
                    language=language,
                )
                if job.status == TranscriptionJob.Status.PENDING:
                    _kickoff_worker(job.id)
                    messages.success(request, 'Transcription job queued. Processing has started in the background.')
                else:
                    messages.info(request, 'An active transcription job already exists for this audio file.')
                return redirect('transcripts:job_detail', job_id=job.pk)
            except TranscriptionError as exc:
                messages.error(request, str(exc))
        else:
            messages.error(request, 'Please correct the errors below.')

    jobs = _scoped_jobs(request.user).filter(meeting=meeting).order_by('-created_at')
    audio_files = MeetingFile.objects.filter(meeting=meeting, file_type=MeetingFile.FileType.AUDIO).order_by('-created_at')
    transcripts = Transcript.objects.filter(meeting=meeting).select_related('job', 'audio_file').order_by('-created_at')
    context = {
        'meeting': meeting,
        'form': form,
        'jobs': jobs,
        'audio_files': audio_files,
        'transcripts': transcripts,
        'can_manage': can_manage,
    }
    return render(request, 'transcripts/meeting_transcription.html', context)


@login_required
@require_GET
def job_detail_view(request: HttpRequest, job_id) -> HttpResponse:
    job = get_object_or_404(_scoped_jobs(request.user), pk=job_id)
    transcript = Transcript.objects.filter(job=job).first()
    return render(request, 'transcripts/job_detail.html', {
        'job': job,
        'meeting': job.meeting,
        'transcript': transcript,
        'can_manage': _can_manage(request.user, job.meeting),
    })


@login_required
@require_POST
def retry_job_view(request: HttpRequest, job_id) -> HttpResponse:
    job = get_object_or_404(_scoped_jobs(request.user), pk=job_id)
    _require_manage(request, job.meeting)
    try:
        new_job = retry_transcription_job(job, requested_by=request.user)
        _kickoff_worker(new_job.id)
        messages.success(request, 'Retry queued. A new transcription job was created.')
        return redirect('transcripts:job_detail', job_id=new_job.pk)
    except TranscriptionError as exc:
        messages.error(request, str(exc))
        return redirect('transcripts:job_detail', job_id=job.pk)


def _get_transcript_for_user(request: HttpRequest, transcript_id):
    qs = Transcript.objects.select_related('meeting', 'job', 'audio_file', 'organization')
    if request.user.is_super_admin:
        return get_object_or_404(qs, pk=transcript_id)
    if not request.user.organization_id:
        raise Http404()
    return get_object_or_404(qs, pk=transcript_id, organization_id=request.user.organization_id)


@login_required
@require_GET
def transcript_detail_view(request: HttpRequest, transcript_id) -> HttpResponse:
    transcript = _get_transcript_for_user(request, transcript_id)
    segments = transcript.segments.select_related('speaker', 'speaker__participant', 'edited_by').all()
    speakers = transcript.speakers.select_related('participant').all()
    return render(request, 'transcripts/transcript_detail.html', {
        'transcript': transcript,
        'meeting': transcript.meeting,
        'segments': segments,
        'speakers': speakers,
        'can_manage': _can_manage(request.user, transcript.meeting),
    })


@login_required
@require_http_methods(['GET', 'POST'])
def transcript_edit_view(request: HttpRequest, transcript_id) -> HttpResponse:
    transcript = _get_transcript_for_user(request, transcript_id)
    _require_manage(request, transcript.meeting)
    segments = list(transcript.segments.select_related('speaker').all())

    if request.method == 'POST':
        # Update segment texts; preserve original_text (already stored at creation).
        updated = 0
        with transaction.atomic():
            for seg in segments:
                field = f'segment_{seg.id}'
                speaker_field = f'speaker_{seg.id}'
                new_text = (request.POST.get(field) or '').strip()
                new_speaker_id = (request.POST.get(speaker_field) or '').strip()
                changed = False
                if new_text and new_text != seg.text:
                    seg.text = new_text
                    seg.edited_at = timezone.now()
                    seg.edited_by = request.user
                    changed = True
                if new_speaker_id:
                    if new_speaker_id == '__none__':
                        if seg.speaker_id is not None:
                            seg.speaker = None
                            seg.speaker_label = ''
                            changed = True
                    else:
                        speaker = Speaker.objects.filter(transcript=transcript, pk=new_speaker_id).first()
                        if speaker and seg.speaker_id != speaker.id:
                            seg.speaker = speaker
                            seg.speaker_label = speaker.label
                            changed = True
                if changed:
                    seg.save()
                    updated += 1

            # Rebuild full_text from segments in order.
            transcript.full_text = '\n'.join(s.text for s in transcript.segments.order_by('index'))
            transcript.save(update_fields=['full_text', 'updated_at'])

        messages.success(request, f'Transcript updated ({updated} segment(s) changed).')
        return redirect('transcripts:transcript_detail', transcript_id=transcript.pk)

    speakers = list(transcript.speakers.select_related('participant').all())
    return render(request, 'transcripts/transcript_edit.html', {
        'transcript': transcript,
        'meeting': transcript.meeting,
        'segments': segments,
        'speakers': speakers,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def speaker_assignment_view(request: HttpRequest, transcript_id) -> HttpResponse:
    transcript = _get_transcript_for_user(request, transcript_id)
    _require_manage(request, transcript.meeting)
    speakers = list(transcript.speakers.select_related('participant').all())

    if request.method == 'POST':
        updated = 0
        for speaker in speakers:
            prefix = f'speaker_{speaker.id}_'
            display_name = (request.POST.get(prefix + 'display_name') or '').strip()
            participant_id = (request.POST.get(prefix + 'participant') or '').strip()
            changed = False
            if speaker.display_name != display_name:
                speaker.display_name = display_name
                changed = True
            new_participant_id = None
            if participant_id:
                # ensure participant belongs to same meeting
                from apps.meetings.models import MeetingParticipant
                if MeetingParticipant.objects.filter(pk=participant_id, meeting=transcript.meeting).exists():
                    new_participant_id = participant_id
            if str(speaker.participant_id or '') != str(new_participant_id or ''):
                speaker.participant_id = new_participant_id
                changed = True
            if changed:
                speaker.save()
                updated += 1
        messages.success(request, f'Speaker assignments updated ({updated} changed).')
        return redirect('transcripts:transcript_detail', transcript_id=transcript.pk)

    participants = transcript.meeting.participants.all()
    return render(request, 'transcripts/speaker_assignment.html', {
        'transcript': transcript,
        'meeting': transcript.meeting,
        'speakers': speakers,
        'participants': participants,
    })
