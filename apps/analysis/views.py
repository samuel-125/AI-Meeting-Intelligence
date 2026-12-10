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
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.transcripts.models import Transcript
from .models import AnalysisEvidence, MeetingActionItem, MeetingAnalysis, MeetingDecision, MeetingSummary
from .services import AnalysisError, create_analysis_job, retry_analysis_job


def _scoped_transcripts(user):
    qs = Transcript.objects.select_related('meeting', 'organization')
    if user.is_super_admin:
        return qs
    if not user.organization_id:
        return qs.none()
    return qs.filter(organization_id=user.organization_id)


def _scoped_jobs(user):
    qs = MeetingAnalysis.objects.select_related('meeting', 'transcript', 'organization', 'requested_by')
    if user.is_super_admin:
        return qs
    if not user.organization_id:
        return qs.none()
    return qs.filter(organization_id=user.organization_id)


def _can_manage(user, meeting) -> bool:
    if user.is_super_admin:
        return True
    return user.organization_id == meeting.organization_id and (getattr(user, 'is_org_manager', False) or meeting.created_by_id == user.id)


def _require_manage(request, meeting):
    if not _can_manage(request.user, meeting):
        raise PermissionDenied('You do not have permission to manage analysis for this meeting.')


def _kickoff(job_id):
    try:
        subprocess.Popen([sys.executable, str(settings.BASE_DIR / 'manage.py'), 'process_analyses', '--job-id', str(job_id)],
                         cwd=str(settings.BASE_DIR), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    except Exception:
        pass


@login_required
@require_http_methods(['GET', 'POST'])
def transcript_analysis_view(request: HttpRequest, transcript_id):
    transcript = get_object_or_404(_scoped_transcripts(request.user), pk=transcript_id)
    meeting = transcript.meeting
    can_manage = _can_manage(request.user, meeting)
    if request.method == 'POST':
        _require_manage(request, meeting)
        try:
            job = create_analysis_job(transcript=transcript, requested_by=request.user)
            if job.status == MeetingAnalysis.Status.PENDING:
                _kickoff(job.id)
                messages.success(request, 'AI analysis job queued. Processing has started in the background.')
            else:
                messages.info(request, 'An active analysis job already exists for this transcript.')
            return redirect('analysis:job_detail', job_id=job.pk)
        except AnalysisError as exc:
            messages.error(request, str(exc))
    jobs = _scoped_jobs(request.user).filter(transcript=transcript)
    summaries = MeetingSummary.objects.filter(transcript=transcript).select_related('analysis').order_by('-created_at')
    return render(request, 'analysis/transcript_analysis.html', {'transcript': transcript, 'meeting': meeting, 'jobs': jobs, 'summaries': summaries, 'can_manage': can_manage})


@login_required
@require_GET
def job_detail_view(request: HttpRequest, job_id):
    job = get_object_or_404(_scoped_jobs(request.user), pk=job_id)
    summary = MeetingSummary.objects.filter(analysis=job).first()
    return render(request, 'analysis/job_detail.html', {'job': job, 'meeting': job.meeting, 'transcript': job.transcript, 'summary': summary, 'can_manage': _can_manage(request.user, job.meeting)})


@login_required
@require_POST
def retry_job_view(request: HttpRequest, job_id):
    job = get_object_or_404(_scoped_jobs(request.user), pk=job_id)
    _require_manage(request, job.meeting)
    try:
        new_job = retry_analysis_job(job, requested_by=request.user)
        _kickoff(new_job.id)
        messages.success(request, 'Analysis retry queued.')
        return redirect('analysis:job_detail', job_id=new_job.pk)
    except AnalysisError as exc:
        messages.error(request, str(exc))
        return redirect('analysis:job_detail', job_id=job.pk)


@login_required
@require_GET
def summary_view(request: HttpRequest, job_id):
    job = get_object_or_404(_scoped_jobs(request.user), pk=job_id)
    summary = get_object_or_404(MeetingSummary, analysis=job)
    decisions = job.decisions.all()
    actions = job.action_items.all()
    return render(request, 'analysis/summary.html', {'job': job, 'meeting': job.meeting, 'transcript': job.transcript, 'summary': summary, 'decisions': decisions, 'actions': actions, 'can_manage': _can_manage(request.user, job.meeting)})


@login_required
@require_http_methods(['GET', 'POST'])
def decisions_review_view(request: HttpRequest, job_id):
    job = get_object_or_404(_scoped_jobs(request.user), pk=job_id)
    can_manage = _can_manage(request.user, job.meeting)
    if request.method == 'POST':
        _require_manage(request, job.meeting)
        decision_id = request.POST.get('decision_id')
        decision = get_object_or_404(MeetingDecision, pk=decision_id, analysis=job)
        decision.status = request.POST.get('status', decision.status)
        decision.review_status = request.POST.get('review_status', decision.review_status)
        decision.review_notes = (request.POST.get('review_notes') or '').strip()
        decision.title = (request.POST.get('title') or decision.title).strip()
        decision.description = (request.POST.get('description') or decision.description).strip()
        decision.responsible_person = (request.POST.get('responsible_person') or '').strip()
        decision.reviewed_by = request.user
        decision.reviewed_at = timezone.now()
        decision.needs_review = decision.review_status == MeetingDecision.ReviewStatus.PENDING_REVIEW
        decision.save()
        messages.success(request, 'Decision updated.')
        return redirect('analysis:decisions_review', job_id=job.pk)
    decisions = job.decisions.prefetch_related('evidence', 'evidence__segment').all()
    return render(request, 'analysis/decisions_review.html', {'job': job, 'meeting': job.meeting, 'decisions': decisions, 'can_manage': can_manage, 'status_choices': MeetingDecision.Status.choices, 'review_choices': MeetingDecision.ReviewStatus.choices})


@login_required
@require_http_methods(['GET', 'POST'])
def action_items_review_view(request: HttpRequest, job_id):
    job = get_object_or_404(_scoped_jobs(request.user), pk=job_id)
    can_manage = _can_manage(request.user, job.meeting)
    participants = job.meeting.participants.all()
    if request.method == 'POST':
        _require_manage(request, job.meeting)
        action_id = request.POST.get('action_id')
        action = get_object_or_404(MeetingActionItem, pk=action_id, analysis=job)
        action.title = (request.POST.get('title') or action.title).strip()
        action.description = (request.POST.get('description') or action.description).strip()
        owner_participant = (request.POST.get('owner_participant') or '').strip()
        action.owner_participant_id = owner_participant or None
        action.owner_name = (request.POST.get('owner_name') or '').strip()
        if action.owner_participant_id:
            action.owner_uncertain = False
            action.owner_name = ''
        else:
            action.owner_uncertain = not bool(action.owner_name)
        due_date = (request.POST.get('due_date') or '').strip()
        action.due_date = due_date or None
        action.due_date_text = (request.POST.get('due_date_text') or '').strip()
        action.priority = request.POST.get('priority', action.priority)
        action.status = request.POST.get('status', action.status)
        action.review_status = request.POST.get('review_status', action.review_status)
        action.review_notes = (request.POST.get('review_notes') or '').strip()
        action.reviewed_by = request.user
        action.reviewed_at = timezone.now()
        action.needs_review = action.review_status == MeetingActionItem.ReviewStatus.PENDING_REVIEW
        action.save()
        messages.success(request, 'Action item updated.')
        return redirect('analysis:action_items_review', job_id=job.pk)
    actions = job.action_items.select_related('owner_participant').prefetch_related('evidence', 'evidence__segment').all()
    return render(request, 'analysis/action_items_review.html', {'job': job, 'meeting': job.meeting, 'actions': actions, 'participants': participants, 'can_manage': can_manage, 'priority_choices': MeetingActionItem.Priority.choices, 'status_choices': MeetingActionItem.Status.choices, 'review_choices': MeetingActionItem.ReviewStatus.choices})
