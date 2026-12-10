from __future__ import annotations

import json
import logging
from datetime import date

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.transcripts.models import Transcript, TranscriptSegment
from .models import AnalysisEvidence, MeetingActionItem, MeetingAnalysis, MeetingDecision, MeetingSummary
from .providers import get_analysis_provider
from .schemas import SchemaValidationError, analysis_json_schema, validate_analysis_payload

logger = logging.getLogger(__name__)


class AnalysisError(Exception):
    pass


def _build_prompt(*, meeting, transcript: Transcript, segments: list[TranscriptSegment]) -> str:
    participant_lines = []
    for p in meeting.participants.all():
        participant_lines.append(f'- {p.name}' + (f' <{p.email}>' if p.email else ''))
    participants = '\n'.join(participant_lines) or '- (no participants recorded)'

    seg_lines = []
    for s in segments:
        ts = ''
        if s.start_time is not None or s.end_time is not None:
            st = '' if s.start_time is None else f'{s.start_time:.2f}s'
            et = '' if s.end_time is None else f'{s.end_time:.2f}s'
            ts = f' [{st}-{et}]'
        speaker = s.speaker.resolved_name if s.speaker_id else (s.speaker_label or 'Unknown speaker')
        seg_lines.append(f"[SEGMENT_ID={s.id}] {speaker}{ts}: {s.text}")

    return f"""Analyze the following meeting transcript and extract structured meeting intelligence.

RULES (must follow):
- Use only information explicitly supported by the transcript.
- Do not invent facts, decisions, owners, deadlines, or transcript content.
- A suggestion is NOT automatically a confirmed decision. Use CONFIRMED only when there is clear agreement/confirmation in transcript; otherwise PROPOSED or NEEDS_REVIEW.
- For action items: owner must be a clearly identified meeting participant/name from transcript; otherwise owner_name="" and owner_uncertain=true.
- Deadline: extract only if supported by transcript. If relative date is unclear, keep due_date null and preserve wording in due_date_text. If none, due_date=null and due_date_text="".
- Priority only when explicitly supported; otherwise UNSPECIFIED.
- All action item status values must be PENDING_REVIEW.
- Every decision/action item must include evidence_segment_ids referencing relevant SEGMENT_ID values from the transcript. If no evidence, still return item but it will be marked needs review.
- Preserve original language. Do not translate.
- Return JSON only.

MEETING CONTEXT:
- Meeting title: {meeting.title}
- Meeting date: {meeting.meeting_date.isoformat()}
- Organization: {meeting.organization.name}
- Participants:
{participants}

TRANSCRIPT SEGMENTS:
{chr(10).join(seg_lines) if seg_lines else transcript.full_text}
"""


def validate_transcript_for_analysis(transcript: Transcript) -> None:
    if not (transcript.full_text or '').strip() and not transcript.segments.exists():
        raise AnalysisError('Transcript has no content to analyze.')


def create_analysis_job(*, transcript: Transcript, requested_by=None) -> MeetingAnalysis:
    meeting = transcript.meeting
    if transcript.organization_id != meeting.organization_id:
        raise AnalysisError('Transcript organization mismatch.')
    validate_transcript_for_analysis(transcript)

    existing = MeetingAnalysis.objects.filter(
        transcript=transcript,
        status__in=[MeetingAnalysis.Status.PENDING, MeetingAnalysis.Status.PROCESSING],
    ).first()
    if existing:
        return existing

    return MeetingAnalysis.objects.create(
        organization=meeting.organization,
        meeting=meeting,
        transcript=transcript,
        requested_by=requested_by,
        status=MeetingAnalysis.Status.PENDING,
        provider=getattr(settings, 'AI_PROVIDER', 'openai'),
        model_name=getattr(settings, 'AI_MODEL', ''),
    )


def retry_analysis_job(job: MeetingAnalysis, *, requested_by=None) -> MeetingAnalysis:
    if job.status not in {MeetingAnalysis.Status.FAILED, MeetingAnalysis.Status.COMPLETED}:
        raise AnalysisError('Only failed or completed analyses can be retried.')
    validate_transcript_for_analysis(job.transcript)
    return MeetingAnalysis.objects.create(
        organization=job.organization,
        meeting=job.meeting,
        transcript=job.transcript,
        requested_by=requested_by or job.requested_by,
        status=MeetingAnalysis.Status.PENDING,
        provider=getattr(settings, 'AI_PROVIDER', job.provider or 'openai'),
        model_name=getattr(settings, 'AI_MODEL', job.model_name or ''),
    )


def _parse_due_date(value: str | None):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except Exception:
        return None


@transaction.atomic
def _store_validated_result(*, job: MeetingAnalysis, validated: dict, raw_payload: dict) -> None:
    MeetingSummary.objects.filter(analysis=job).delete()
    MeetingDecision.objects.filter(analysis=job).delete()
    MeetingActionItem.objects.filter(analysis=job).delete()
    AnalysisEvidence.objects.filter(analysis=job).delete()

    MeetingSummary.objects.create(
        analysis=job,
        organization=job.organization,
        meeting=job.meeting,
        transcript=job.transcript,
        executive_summary=validated['summary']['executive_summary'],
        topics=validated['summary']['topics'],
        key_points=validated['summary']['key_points'],
        decisions_overview=validated['summary']['decisions_overview'],
        action_items_overview=validated['summary']['action_items_overview'],
        unresolved_questions=validated['summary']['unresolved_questions'],
    )

    seg_map = {str(s.id): s for s in job.transcript.segments.all()}

    for item in validated['decisions']:
        decision = MeetingDecision.objects.create(
            analysis=job,
            organization=job.organization,
            meeting=job.meeting,
            transcript=job.transcript,
            title=item['title'],
            description=item['description'],
            status=item['status'].lower(),
            responsible_person=item['responsible_person'],
            speaker_label=item['speaker_label'],
            confidence=item['confidence'],
            needs_review=item['needs_review'] or item['status'].upper() != 'CONFIRMED',
            review_status=MeetingDecision.ReviewStatus.PENDING_REVIEW,
        )
        for seg_id in item['evidence_segment_ids']:
            seg = seg_map.get(seg_id)
            if not seg:
                continue
            AnalysisEvidence.objects.create(
                analysis=job, decision=decision, segment=seg,
                quote=seg.text[:500], start_time=seg.start_time, end_time=seg.end_time, speaker_label=seg.speaker_label,
            )

    for item in validated['action_items']:
        owner_name = item['owner_name']
        owner_uncertain = item['owner_uncertain'] or not owner_name
        action = MeetingActionItem.objects.create(
            analysis=job,
            organization=job.organization,
            meeting=job.meeting,
            transcript=job.transcript,
            title=item['title'],
            description=item['description'],
            owner_name='' if owner_uncertain else owner_name,
            owner_uncertain=owner_uncertain,
            due_date=_parse_due_date(item['due_date']),
            due_date_text=item['due_date_text'],
            priority=item['priority'].lower(),
            status=MeetingActionItem.Status.PENDING_REVIEW,
            speaker_label=item['speaker_label'],
            confidence=item['confidence'],
            needs_review=True,
            review_status=MeetingActionItem.ReviewStatus.PENDING_REVIEW,
        )
        for seg_id in item['evidence_segment_ids']:
            seg = seg_map.get(seg_id)
            if not seg:
                continue
            AnalysisEvidence.objects.create(
                analysis=job, action_item=action, segment=seg,
                quote=seg.text[:500], start_time=seg.start_time, end_time=seg.end_time, speaker_label=seg.speaker_label,
            )

    job.raw_response = raw_payload
    job.validated_output = validated
    job.save(update_fields=['raw_response', 'validated_output', 'updated_at'])


def process_analysis_job(job_id) -> MeetingAnalysis:
    job = MeetingAnalysis.objects.select_related('meeting', 'transcript', 'organization').get(pk=job_id)
    if job.status in {MeetingAnalysis.Status.COMPLETED, MeetingAnalysis.Status.PROCESSING}:
        return job

    validate_transcript_for_analysis(job.transcript)
    job.mark_processing()

    try:
        segments = list(job.transcript.segments.order_by('index'))
        valid_segment_ids = {str(s.id) for s in segments}
        prompt = _build_prompt(meeting=job.meeting, transcript=job.transcript, segments=segments)
        provider = get_analysis_provider(job.provider)
        result = provider.analyze(prompt=prompt, schema=analysis_json_schema())
        parsed = result.parsed_json
        if parsed is None:
            raise AnalysisError('Provider returned no parsed JSON.')
        validated = validate_analysis_payload(parsed, valid_segment_ids=valid_segment_ids)
        _store_validated_result(job=job, validated=validated, raw_payload=parsed)
        job.provider = result.provider or job.provider
        job.model_name = result.model_name or job.model_name
        job.save(update_fields=['provider', 'model_name', 'updated_at'])
        job.mark_completed()
        logger.info('Analysis job %s completed', job.id)
    except (SchemaValidationError, AnalysisError, ValueError, json.JSONDecodeError) as exc:
        logger.exception('Analysis job %s failed', job.id)
        job.mark_failed(str(exc)[:1000])
    except Exception as exc:
        logger.exception('Analysis job %s failed', job.id)
        job.mark_failed(str(exc)[:1000])
    return job


def process_pending_analysis_jobs(limit: int = 10) -> int:
    processed = 0
    ids = list(MeetingAnalysis.objects.filter(status=MeetingAnalysis.Status.PENDING).order_by('created_at').values_list('id', flat=True)[:limit])
    for job_id in ids:
        process_analysis_job(job_id)
        processed += 1
    return processed
