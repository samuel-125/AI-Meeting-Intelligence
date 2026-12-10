
from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import get_valid_filename
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST
import calendar as pycal
from datetime import date, timedelta

from apps.accounts.models import CustomUser

from .forms import MeetingFileUploadForm, MeetingForm, ParticipantForm
from .models import Meeting, MeetingFile, MeetingParticipant


def _meeting_queryset_for_user(user):
    qs = Meeting.objects.select_related('organization', 'created_by').annotate(
        participant_count_annotated=Count('participants', distinct=True),
        file_count_annotated=Count('files', distinct=True),
    ).order_by('-meeting_date', '-start_time', '-created_at')
    if user.is_super_admin:
        return qs
    if not user.organization_id:
        return qs.none()
    return qs.filter(organization_id=user.organization_id)


def _get_meeting_for_view(request: HttpRequest, pk) -> Meeting:
    meeting = get_object_or_404(_meeting_queryset_for_user(request.user), pk=pk)
    return meeting


def _can_manage_meeting(user, meeting: Meeting) -> bool:
    if user.is_super_admin:
        return True
    if meeting.organization_id != user.organization_id:
        return False
    return user.is_org_manager or meeting.created_by_id == user.id


def _require_meeting_manage(request: HttpRequest, meeting: Meeting) -> None:
    if not _can_manage_meeting(request.user, meeting):
        raise PermissionDenied('You do not have permission to modify this meeting.')


@login_required
@require_GET
def meeting_list_view(request: HttpRequest) -> HttpResponse:
    qs = _meeting_queryset_for_user(request.user)
    q = (request.GET.get('q') or '').strip()
    status = (request.GET.get('status') or '').strip()
    date_from = (request.GET.get('date_from') or '').strip()
    date_to = (request.GET.get('date_to') or '').strip()

    if q:
        qs = qs.filter(title__icontains=q)
    if status:
        qs = qs.filter(status=status)
    if date_from:
        qs = qs.filter(meeting_date__gte=date_from)
    if date_to:
        qs = qs.filter(meeting_date__lte=date_to)

    paginator = Paginator(qs, 10)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'page_obj': page_obj,
        'meetings': page_obj.object_list,
        'q': q,
        'status_filter': status,
        'date_from': date_from,
        'date_to': date_to,
        'status_choices': Meeting.Status.choices,
    }
    return render(request, 'meetings/meeting_list.html', context)


@login_required
@require_http_methods(['GET', 'POST'])
def meeting_create_view(request: HttpRequest) -> HttpResponse:
    user = request.user
    if not user.is_super_admin and not user.organization_id:
        messages.error(request, 'You must belong to an organization before creating meetings.')
        return redirect('dashboard:index')

    form = MeetingForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        meeting = form.save(commit=False)
        meeting.created_by = user
        if user.is_super_admin:
            # Super admin must have an organization to scope to; use their org if set.
            if not user.organization_id:
                form.add_error(None, 'Super admin must belong to an organization to create a meeting in this workspace.')
                return render(request, 'meetings/meeting_form.html', {'form': form, 'mode': 'create'})
            meeting.organization_id = user.organization_id
        else:
            meeting.organization_id = user.organization_id
        meeting.save()
        try:
            from apps.notifications.services import notify_user
            from apps.notifications.models import Notification
            for member in meeting.organization.users.filter(is_active=True).exclude(pk=user.pk)[:200]:
                if getattr(member, 'notify_meeting_updates', True):
                    notify_user(recipient=member, organization=meeting.organization, actor=user, meeting=meeting, notification_type=Notification.Type.MEETING_CREATED, title='New meeting created', message=f'Meeting created: {meeting.title}', dedupe_key=f'meeting_created:{meeting.id}:{member.id}')
        except Exception:
            pass
        messages.success(request, 'Meeting created successfully.')
        return redirect('meetings:meeting_detail', pk=meeting.pk)

    return render(request, 'meetings/meeting_form.html', {'form': form, 'mode': 'create'})


@login_required
@require_GET
def meeting_detail_view(request: HttpRequest, pk) -> HttpResponse:
    meeting = _get_meeting_for_view(request, pk)
    participants = meeting.participants.select_related('added_by').all()
    files = meeting.files.select_related('uploaded_by').all()
    context = {
        'meeting': meeting,
        'participants': participants,
        'files': files,
        'participant_form': ParticipantForm(),
        'upload_form': MeetingFileUploadForm(),
        'can_manage': _can_manage_meeting(request.user, meeting),
    }
    return render(request, 'meetings/meeting_detail.html', context)


@login_required
@require_http_methods(['GET', 'POST'])
def meeting_edit_view(request: HttpRequest, pk) -> HttpResponse:
    meeting = _get_meeting_for_view(request, pk)
    _require_meeting_manage(request, meeting)

    form = MeetingForm(request.POST or None, instance=meeting)
    if request.method == 'POST' and form.is_valid():
        meeting = form.save()
        try:
            from apps.notifications.services import notify_user
            from apps.notifications.models import Notification
            for member in meeting.organization.users.filter(is_active=True).exclude(pk=request.user.pk)[:200]:
                if getattr(member, 'notify_meeting_updates', True):
                    notify_user(
                        recipient=member,
                        organization=meeting.organization,
                        actor=request.user,
                        meeting=meeting,
                        notification_type=Notification.Type.MEETING_UPDATED,
                        title='Meeting updated',
                        message=f'Meeting updated: {meeting.title} ({meeting.meeting_date} {meeting.start_time})',
                        dedupe_key='',
                    )
        except Exception:
            pass
        messages.success(request, 'Meeting updated successfully.')
        return redirect('meetings:meeting_detail', pk=meeting.pk)

    return render(request, 'meetings/meeting_form.html', {'form': form, 'mode': 'edit', 'meeting': meeting})


@login_required
@require_http_methods(['GET', 'POST'])
def meeting_delete_view(request: HttpRequest, pk) -> HttpResponse:
    meeting = _get_meeting_for_view(request, pk)
    _require_meeting_manage(request, meeting)

    if request.method == 'POST':
        title = meeting.title
        meeting.delete()
        messages.success(request, f'Meeting "{title}" was deleted.')
        return redirect('meetings:meeting_list')

    return render(request, 'meetings/meeting_confirm_delete.html', {'meeting': meeting})


@login_required
@require_POST
def participant_add_view(request: HttpRequest, pk) -> HttpResponse:
    meeting = _get_meeting_for_view(request, pk)
    _require_meeting_manage(request, meeting)

    form = ParticipantForm(request.POST)
    if form.is_valid():
        name = form.cleaned_data['name']
        email = form.cleaned_data['email']
        role_title = form.cleaned_data.get('role_title', '')

        # Prevent duplicates in same meeting.
        dup_q = Q(meeting=meeting, name__iexact=name, email__iexact=email)
        if email:
            dup_q = dup_q | Q(meeting=meeting, email__iexact=email)
        if MeetingParticipant.objects.filter(dup_q).exists():
            messages.error(request, 'This participant is already added to the meeting.')
            return redirect('meetings:meeting_detail', pk=meeting.pk)

        MeetingParticipant.objects.create(
            meeting=meeting,
            name=name,
            email=email,
            role_title=role_title,
            added_by=request.user,
        )
        messages.success(request, 'Participant added.')
    else:
        for errs in form.errors.values():
            for err in errs:
                messages.error(request, err)
    return redirect('meetings:meeting_detail', pk=meeting.pk)


@login_required
@require_POST
def participant_remove_view(request: HttpRequest, pk, participant_id) -> HttpResponse:
    meeting = _get_meeting_for_view(request, pk)
    _require_meeting_manage(request, meeting)

    participant = get_object_or_404(MeetingParticipant, pk=participant_id, meeting=meeting)
    participant.delete()
    messages.success(request, 'Participant removed.')
    return redirect('meetings:meeting_detail', pk=meeting.pk)


@login_required
@require_POST
def meeting_file_upload_view(request: HttpRequest, pk) -> HttpResponse:
    meeting = _get_meeting_for_view(request, pk)
    _require_meeting_manage(request, meeting)

    form = MeetingFileUploadForm(request.POST, request.FILES)
    if form.is_valid():
        uploaded = form.cleaned_data['file']
        file_type = form.cleaned_data['file_type']
        original_name = get_valid_filename(uploaded.name or 'upload')[:255]
        MeetingFile.objects.create(
            meeting=meeting,
            organization=meeting.organization,
            uploaded_by=request.user,
            file=uploaded,
            original_name=original_name,
            file_type=file_type,
            content_type=(getattr(uploaded, 'content_type', '') or '')[:150],
            size_bytes=uploaded.size,
        )
        messages.success(request, 'File uploaded successfully.')
    else:
        for errs in form.errors.values():
            for err in errs:
                messages.error(request, err)
    return redirect('meetings:meeting_detail', pk=meeting.pk)


@login_required
@require_GET
def meeting_file_download_view(request: HttpRequest, pk, file_id) -> HttpResponse:
    meeting = _get_meeting_for_view(request, pk)
    meeting_file = get_object_or_404(MeetingFile, pk=file_id, meeting=meeting, organization=meeting.organization)

    if not meeting_file.file:
        raise Http404('File not found.')
    try:
        fh = meeting_file.file.open('rb')
    except FileNotFoundError as exc:
        raise Http404('File not found.') from exc

    response = FileResponse(fh, as_attachment=True, filename=meeting_file.original_name)
    return response


@login_required
@require_POST
def meeting_file_delete_view(request: HttpRequest, pk, file_id) -> HttpResponse:
    meeting = _get_meeting_for_view(request, pk)
    _require_meeting_manage(request, meeting)

    meeting_file = get_object_or_404(MeetingFile, pk=file_id, meeting=meeting, organization=meeting.organization)
    name = meeting_file.original_name
    # Delete file from storage, then DB row.
    meeting_file.file.delete(save=False)
    meeting_file.delete()
    messages.success(request, f'File "{name}" was deleted.')
    return redirect('meetings:meeting_detail', pk=meeting.pk)


@login_required
@require_GET
def meeting_calendar_view(request: HttpRequest) -> HttpResponse:
    qs = _meeting_queryset_for_user(request.user)
    status = (request.GET.get('status') or '').strip()
    view = (request.GET.get('view') or 'month').strip().lower()
    if view not in {'month', 'week', 'day'}:
        view = 'month'
    if status:
        qs = qs.filter(status=status)

    today = timezone.localdate()
    try:
        current = date.fromisoformat(request.GET.get('date') or today.isoformat())
    except Exception:
        current = today

    if view == 'day':
        start = end = current
        prev_date = (current - timedelta(days=1)).isoformat()
        next_date = (current + timedelta(days=1)).isoformat()
        title = current.strftime('%B %d, %Y')
    elif view == 'week':
        start = current - timedelta(days=current.weekday())  # Monday
        end = start + timedelta(days=6)
        prev_date = (start - timedelta(days=7)).isoformat()
        next_date = (start + timedelta(days=7)).isoformat()
        title = f"Week of {start.strftime('%b %d, %Y')}"
    else:
        start = current.replace(day=1)
        last_day = pycal.monthrange(current.year, current.month)[1]
        end = current.replace(day=last_day)
        prev_month = (start - timedelta(days=1)).replace(day=1)
        next_month = (end + timedelta(days=1))
        prev_date = prev_month.isoformat()
        next_date = next_month.isoformat()
        title = current.strftime('%B %Y')

    meetings = list(qs.filter(meeting_date__gte=start, meeting_date__lte=end).order_by('meeting_date', 'start_time'))
    by_day = {}
    for m in meetings:
        by_day.setdefault(m.meeting_date.isoformat(), []).append(m)

    # month grid
    weeks = []
    if view == 'month':
        cal = pycal.Calendar(firstweekday=0)
        for week in cal.monthdatescalendar(current.year, current.month):
            weeks.append([{
                'date': d,
                'in_month': d.month == current.month,
                'is_today': d == today,
                'meetings': by_day.get(d.isoformat(), []),
            } for d in week])
    elif view == 'week':
        week_days = []
        for i in range(7):
            d = start + timedelta(days=i)
            week_days.append({'date': d, 'in_month': True, 'is_today': d == today, 'meetings': by_day.get(d.isoformat(), [])})
        weeks = [week_days]

    upcoming = list(_meeting_queryset_for_user(request.user).filter(meeting_date__gte=today).exclude(status=Meeting.Status.CANCELLED).order_by('meeting_date', 'start_time')[:8])

    context = {
        'meetings': meetings,
        'weeks': weeks,
        'by_day': by_day,
        'view_mode': view,
        'current_date': current.isoformat(),
        'prev_date': prev_date,
        'next_date': next_date,
        'title': title,
        'status_filter': status,
        'status_choices': Meeting.Status.choices,
        'upcoming': upcoming,
        'today': today.isoformat(),
    }
    return render(request, 'meetings/meeting_calendar.html', context)
