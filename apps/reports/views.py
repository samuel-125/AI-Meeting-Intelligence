from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET

from apps.meetings.models import Meeting
from .services import generate_meeting_docx, generate_meeting_pdf


def _get_meeting(user, meeting_id):
    qs = Meeting.objects.select_related('organization')
    if user.is_super_admin:
        return get_object_or_404(qs, pk=meeting_id)
    if not user.organization_id:
        raise Http404()
    return get_object_or_404(qs, pk=meeting_id, organization_id=user.organization_id)


@login_required
@require_GET
def meeting_pdf_report(request, meeting_id):
    meeting = _get_meeting(request.user, meeting_id)
    data = generate_meeting_pdf(meeting)
    resp = HttpResponse(data, content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="meeting-{meeting.id}-report.pdf"'
    return resp


@login_required
@require_GET
def meeting_docx_report(request, meeting_id):
    meeting = _get_meeting(request.user, meeting_id)
    data = generate_meeting_docx(meeting)
    resp = HttpResponse(data, content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    resp['Content-Disposition'] = f'attachment; filename="meeting-{meeting.id}-report.docx"'
    return resp
