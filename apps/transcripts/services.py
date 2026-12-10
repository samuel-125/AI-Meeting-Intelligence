from __future__ import annotations

import logging
from dataclasses import asdict

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.meetings.models import MeetingFile

from .models import Speaker, Transcript, TranscriptSegment, TranscriptionJob
from .providers import get_transcription_provider

logger = logging.getLogger(__name__)


class TranscriptionError(Exception):
    pass


def validate_audio_file_for_transcription(audio_file: MeetingFile) -> None:
    if audio_file.file_type != MeetingFile.FileType.AUDIO:
        raise TranscriptionError("Selected file is not an audio file.")
    if not audio_file.file:
        raise TranscriptionError("Audio file is missing from storage.")
    # Storage existence check (local storage). For remote storage this may differ, but FileField abstracts.
    try:
        if hasattr(audio_file.file.storage, "exists") and not audio_file.file.storage.exists(audio_file.file.name):
            raise TranscriptionError("Audio file was not found in storage.")
    except TranscriptionError:
        raise
    except Exception:
        # Don't fail hard on storage capability checks; open() will fail later if truly missing.
        pass
    max_size = int(getattr(settings, "MAX_AUDIO_UPLOAD_SIZE", 25 * 1024 * 1024))
    if audio_file.size_bytes and audio_file.size_bytes > max_size * 4:
        # Soft guardrail for extremely large files; normal upload limit already applies.
        raise TranscriptionError("Audio file is too large to process safely.")


def _default_model_for_provider(provider_name: str) -> str:
    name = (provider_name or "").strip().lower()
    configured = (getattr(settings, "STT_MODEL", "") or "").strip()
    if name == "local":
        if not configured or configured.lower() == "whisper-1":
            return "base"
        return configured
    return configured


def create_transcription_job(*, meeting, audio_file: MeetingFile, requested_by=None, language: str = "") -> TranscriptionJob:
    if audio_file.meeting_id != meeting.id:
        raise TranscriptionError("Audio file does not belong to this meeting.")
    if audio_file.organization_id != meeting.organization_id:
        raise TranscriptionError("Audio file organization does not match meeting organization.")
    validate_audio_file_for_transcription(audio_file)

    existing_active = TranscriptionJob.objects.filter(
        audio_file=audio_file,
        status__in=[TranscriptionJob.Status.PENDING, TranscriptionJob.Status.PROCESSING],
    ).first()
    if existing_active:
        return existing_active

    provider_name = (getattr(settings, "STT_PROVIDER", "local") or "local").strip().lower()
    model_name = _default_model_for_provider(provider_name)
    return TranscriptionJob.objects.create(
        organization=meeting.organization,
        meeting=meeting,
        audio_file=audio_file,
        requested_by=requested_by,
        status=TranscriptionJob.Status.PENDING,
        provider=provider_name,
        model_name=model_name,
        language=(language or "").strip(),
    )


def retry_transcription_job(job: TranscriptionJob, *, requested_by=None) -> TranscriptionJob:
    if job.status not in {TranscriptionJob.Status.FAILED, TranscriptionJob.Status.COMPLETED}:
        raise TranscriptionError("Only failed or completed jobs can be retried.")
    validate_audio_file_for_transcription(job.audio_file)

    # Keep old transcript as historical record? We create a new job for clarity.
    provider_name = (getattr(settings, "STT_PROVIDER", job.provider or "local") or "local").strip().lower()
    new_job = TranscriptionJob.objects.create(
        organization=job.organization,
        meeting=job.meeting,
        audio_file=job.audio_file,
        requested_by=requested_by or job.requested_by,
        status=TranscriptionJob.Status.PENDING,
        provider=provider_name,
        model_name=_default_model_for_provider(provider_name) or job.model_name or "",
        language=job.language,
    )
    return new_job


@transaction.atomic
def _store_result(*, job: TranscriptionJob, result) -> Transcript:
    # Remove existing transcript for this job if any (retry safety)
    Transcript.objects.filter(job=job).delete()

    transcript = Transcript.objects.create(
        job=job,
        organization=job.organization,
        meeting=job.meeting,
        audio_file=job.audio_file,
        full_text=result.text or "",
        original_full_text=result.text or "",
        language=result.language or job.language or "",
        provider=result.provider or job.provider or "",
        model_name=result.model_name or job.model_name or "",
        has_timestamps=any(seg.start is not None or seg.end is not None for seg in result.segments),
        has_speaker_labels=bool(result.diarization_available and any(seg.speaker_label for seg in result.segments)),
        diarization_available=bool(result.diarization_available),
    )

    speakers_by_label: dict[str, Speaker] = {}
    if result.diarization_available:
        labels = []
        for seg in result.segments:
            label = (seg.speaker_label or "").strip()
            if label and label not in labels:
                labels.append(label)
        for label in labels:
            speakers_by_label[label] = Speaker.objects.create(transcript=transcript, label=label)

    segments = []
    for idx, seg in enumerate(result.segments):
        label = (seg.speaker_label or "").strip()
        speaker = speakers_by_label.get(label)
        text = (seg.text or "").strip()
        if not text:
            continue
        segments.append(
            TranscriptSegment(
                transcript=transcript,
                speaker=speaker,
                speaker_label=label,
                index=idx,
                start_time=seg.start,
                end_time=seg.end,
                text=text,
                original_text=text,
                confidence=seg.confidence,
            )
        )

    if not segments and (result.text or "").strip():
        segments = [
            TranscriptSegment(
                transcript=transcript,
                index=0,
                text=result.text.strip(),
                original_text=result.text.strip(),
            )
        ]

    TranscriptSegment.objects.bulk_create(segments)

    # Update job metadata
    job.provider = result.provider or job.provider
    job.model_name = result.model_name or job.model_name
    job.detected_language = result.language or ""
    job.duration_seconds = result.duration_seconds
    job.save(update_fields=["provider", "model_name", "detected_language", "duration_seconds", "updated_at"])
    return transcript


def _resolve_file_path(audio_file: MeetingFile) -> str:
    """Return a local filesystem path for the audio file (local storage)."""
    try:
        return audio_file.file.path
    except Exception:
        # Fallback for storages without .path (not expected in this project).
        import tempfile
        from pathlib import Path

        suffix = Path(audio_file.original_name or audio_file.file.name).suffix
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            for chunk in audio_file.file.chunks():
                tmp.write(chunk)
            return tmp.name


def process_transcription_job(job_id) -> TranscriptionJob:
    job = TranscriptionJob.objects.select_related("meeting", "audio_file", "organization").get(pk=job_id)

    if job.status == TranscriptionJob.Status.COMPLETED:
        return job
    if job.status == TranscriptionJob.Status.PROCESSING:
        # Prevent duplicate processing.
        return job

    validate_audio_file_for_transcription(job.audio_file)
    job.mark_processing()

    temp_path = None
    try:
        provider = get_transcription_provider(job.provider)
        try:
            file_path = job.audio_file.file.path
        except Exception:
            file_path = _resolve_file_path(job.audio_file)
            temp_path = file_path
        result = provider.transcribe(file_path=file_path, language=job.language or "")
        _store_result(job=job, result=result)
        job.mark_completed()
        logger.info("Transcription job %s completed", job.id)
    except Exception as exc:
        logger.exception("Transcription job %s failed", job.id)
        job.mark_failed(str(exc)[:1000])
    finally:
        if temp_path:
            try:
                import os
                os.remove(temp_path)
            except Exception:
                pass
    return job


def process_pending_jobs(limit: int = 10) -> int:
    """Process pending jobs (oldest first). Intended for worker command."""
    processed = 0
    job_ids = list(
        TranscriptionJob.objects.filter(status=TranscriptionJob.Status.PENDING)
        .order_by("created_at")
        .values_list("id", flat=True)[:limit]
    )
    for job_id in job_ids:
        process_transcription_job(job_id)
        processed += 1
    return processed
