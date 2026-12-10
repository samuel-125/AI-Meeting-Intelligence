from __future__ import annotations

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.transcripts.models import Transcript
from .models import AnalysisEvidence, MeetingActionItem, MeetingAnalysis, MeetingDecision, MeetingSummary
from .services import AnalysisError, create_analysis_job, retry_analysis_job


def scoped_jobs(user):
    qs = MeetingAnalysis.objects.select_related('meeting','transcript','organization')
    if user.is_super_admin: return qs
    if not user.organization_id: return qs.none()
    return qs.filter(organization_id=user.organization_id)

def can_manage(user, meeting):
    return user.is_super_admin or (user.organization_id == meeting.organization_id and (getattr(user,'is_org_manager',False) or meeting.created_by_id == user.id))


class StartAnalysisAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request, transcript_id):
        transcript = get_object_or_404(Transcript.objects.select_related('meeting'), pk=transcript_id)
        if not request.user.is_super_admin and transcript.organization_id != request.user.organization_id:
            return Response({'detail':'Not found.'}, status=404)
        if not can_manage(request.user, transcript.meeting):
            return Response({'detail':'Permission denied.'}, status=403)
        try:
            job = create_analysis_job(transcript=transcript, requested_by=request.user)
        except AnalysisError as exc:
            return Response({'detail': str(exc)}, status=400)
        from .views import _kickoff
        if job.status == MeetingAnalysis.Status.PENDING:
            _kickoff(job.id)
        return Response({'id': str(job.id), 'status': job.status}, status=201)


class JobStatusAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, job_id):
        job = get_object_or_404(scoped_jobs(request.user), pk=job_id)
        return Response({'id': str(job.id), 'status': job.status, 'provider': job.provider, 'model_name': job.model_name, 'error_message': job.error_message, 'created_at': job.created_at, 'completed_at': job.completed_at})


class RetryAnalysisAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request, job_id):
        job = get_object_or_404(scoped_jobs(request.user), pk=job_id)
        if not can_manage(request.user, job.meeting):
            return Response({'detail':'Permission denied.'}, status=403)
        try:
            new_job = retry_analysis_job(job, requested_by=request.user)
        except AnalysisError as exc:
            return Response({'detail': str(exc)}, status=400)
        from .views import _kickoff
        _kickoff(new_job.id)
        return Response({'id': str(new_job.id), 'status': new_job.status}, status=201)


class SummaryAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, job_id):
        job = get_object_or_404(scoped_jobs(request.user), pk=job_id)
        s = get_object_or_404(MeetingSummary, analysis=job)
        return Response({'executive_summary': s.executive_summary, 'topics': s.topics, 'key_points': s.key_points, 'decisions_overview': s.decisions_overview, 'action_items_overview': s.action_items_overview, 'unresolved_questions': s.unresolved_questions})


class DecisionsAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, job_id):
        job = get_object_or_404(scoped_jobs(request.user), pk=job_id)
        data = []
        for d in job.decisions.all():
            data.append({'id': str(d.id), 'title': d.title, 'description': d.description, 'status': d.status, 'review_status': d.review_status, 'responsible_person': d.responsible_person, 'needs_review': d.needs_review})
        return Response(data)


class DecisionUpdateAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def patch(self, request, decision_id):
        d = get_object_or_404(MeetingDecision.objects.select_related('analysis__meeting'), pk=decision_id)
        if not request.user.is_super_admin and d.organization_id != request.user.organization_id:
            return Response({'detail':'Not found.'}, status=404)
        if not can_manage(request.user, d.meeting):
            return Response({'detail':'Permission denied.'}, status=403)
        for field in ['title','description','status','review_status','responsible_person','review_notes']:
            if field in request.data:
                setattr(d, field, request.data[field])
        d.reviewed_by = request.user
        d.reviewed_at = timezone.now()
        d.needs_review = d.review_status == MeetingDecision.ReviewStatus.PENDING_REVIEW
        d.save()
        return Response({'id': str(d.id), 'status': d.status, 'review_status': d.review_status})


class ActionItemsAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, job_id):
        job = get_object_or_404(scoped_jobs(request.user), pk=job_id)
        data = []
        for a in job.action_items.all():
            data.append({'id': str(a.id), 'title': a.title, 'description': a.description, 'owner_name': a.owner_name, 'owner_participant': str(a.owner_participant_id) if a.owner_participant_id else None, 'due_date': a.due_date, 'due_date_text': a.due_date_text, 'priority': a.priority, 'status': a.status, 'review_status': a.review_status})
        return Response(data)


class ActionItemUpdateAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def patch(self, request, action_id):
        a = get_object_or_404(MeetingActionItem.objects.select_related('analysis__meeting'), pk=action_id)
        if not request.user.is_super_admin and a.organization_id != request.user.organization_id:
            return Response({'detail':'Not found.'}, status=404)
        if not can_manage(request.user, a.meeting):
            return Response({'detail':'Permission denied.'}, status=403)
        for field in ['title','description','owner_name','due_date_text','priority','status','review_status','review_notes']:
            if field in request.data:
                setattr(a, field, request.data[field] or '')
        if 'owner_participant' in request.data:
            a.owner_participant_id = request.data.get('owner_participant') or None
        if 'due_date' in request.data:
            a.due_date = request.data.get('due_date') or None
        if a.owner_participant_id:
            a.owner_uncertain = False
            a.owner_name = ''
        else:
            a.owner_uncertain = not bool(a.owner_name)
        a.reviewed_by = request.user
        a.reviewed_at = timezone.now()
        a.needs_review = a.review_status == MeetingActionItem.ReviewStatus.PENDING_REVIEW
        a.save()
        return Response({'id': str(a.id), 'status': a.status, 'review_status': a.review_status})


class EvidenceAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, job_id):
        job = get_object_or_404(scoped_jobs(request.user), pk=job_id)
        data = []
        for e in AnalysisEvidence.objects.filter(analysis=job).select_related('segment'):
            data.append({'id': str(e.id), 'decision_id': str(e.decision_id) if e.decision_id else None, 'action_item_id': str(e.action_item_id) if e.action_item_id else None, 'segment_id': str(e.segment_id) if e.segment_id else None, 'quote': e.quote, 'start_time': e.start_time, 'end_time': e.end_time, 'speaker_label': e.speaker_label})
        return Response(data)
