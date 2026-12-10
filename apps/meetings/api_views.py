from __future__ import annotations

from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Meeting, MeetingFile, MeetingParticipant
from .permissions import CanManageMeetingObject, IsOrganizationMeetingUser
from .serializers import (
    MeetingFileSerializer,
    MeetingFileUploadSerializer,
    MeetingParticipantSerializer,
    MeetingSerializer,
)


def scoped_meetings(user):
    qs = Meeting.objects.select_related("organization", "created_by").prefetch_related("participants", "files")
    if user.is_super_admin:
        return qs
    if not user.organization_id:
        return qs.none()
    return qs.filter(organization_id=user.organization_id)


class MeetingListCreateAPIView(generics.ListCreateAPIView):
    serializer_class = MeetingSerializer
    permission_classes = [IsAuthenticated, IsOrganizationMeetingUser]

    def get_queryset(self):
        qs = scoped_meetings(self.request.user).order_by("-meeting_date", "-start_time", "-created_at")
        q = (self.request.query_params.get("q") or "").strip()
        status_filter = (self.request.query_params.get("status") or "").strip()
        date_from = (self.request.query_params.get("date_from") or "").strip()
        date_to = (self.request.query_params.get("date_to") or "").strip()
        if q:
            qs = qs.filter(title__icontains=q)
        if status_filter:
            qs = qs.filter(status=status_filter)
        if date_from:
            qs = qs.filter(meeting_date__gte=date_from)
        if date_to:
            qs = qs.filter(meeting_date__lte=date_to)
        return qs

    def perform_create(self, serializer):
        user = self.request.user
        if not user.organization_id:
            raise serializers.ValidationError({"detail": "You must belong to an organization to create meetings."})
        serializer.save(created_by=user, organization_id=user.organization_id)


class MeetingDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = MeetingSerializer
    permission_classes = [IsAuthenticated, IsOrganizationMeetingUser, CanManageMeetingObject]

    def get_queryset(self):
        return scoped_meetings(self.request.user)


class MeetingParticipantListCreateAPIView(generics.ListCreateAPIView):
    serializer_class = MeetingParticipantSerializer
    permission_classes = [IsAuthenticated, IsOrganizationMeetingUser, CanManageMeetingObject]

    def get_meeting(self):
        meeting = get_object_or_404(scoped_meetings(self.request.user), pk=self.kwargs["pk"])
        self.check_object_permissions(self.request, meeting)
        return meeting

    def get_queryset(self):
        meeting = self.get_meeting()
        return MeetingParticipant.objects.filter(meeting=meeting).select_related("added_by")

    def perform_create(self, serializer):
        meeting = self.get_meeting()
        if not (self.request.user.is_super_admin or self.request.user.is_org_manager or meeting.created_by_id == self.request.user.id):
            self.permission_denied(self.request, message="You do not have permission to modify this meeting.")
        name = serializer.validated_data.get("name", "").strip()
        email = (serializer.validated_data.get("email") or "").strip().lower()
        dup_q = Q(meeting=meeting, name__iexact=name, email__iexact=email)
        if email:
            dup_q = dup_q | Q(meeting=meeting, email__iexact=email)
        if MeetingParticipant.objects.filter(dup_q).exists():
            raise serializers.ValidationError({"detail": "This participant is already added to the meeting."})
        serializer.save(meeting=meeting, added_by=self.request.user)


class MeetingParticipantDeleteAPIView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMeetingUser, CanManageMeetingObject]

    def delete(self, request, pk, participant_id):
        meeting = get_object_or_404(scoped_meetings(request.user), pk=pk)
        self.check_object_permissions(request, meeting)
        if not (request.user.is_super_admin or request.user.is_org_manager or meeting.created_by_id == request.user.id):
            return Response({"detail": "You do not have permission to modify this meeting."}, status=status.HTTP_403_FORBIDDEN)
        participant = get_object_or_404(MeetingParticipant, pk=participant_id, meeting=meeting)
        participant.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeetingFileListUploadAPIView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMeetingUser, CanManageMeetingObject]
    parser_classes = [MultiPartParser, FormParser]

    def get_meeting(self, request, pk):
        meeting = get_object_or_404(scoped_meetings(request.user), pk=pk)
        self.check_object_permissions(request, meeting)
        return meeting

    def get(self, request, pk):
        meeting = self.get_meeting(request, pk)
        files = MeetingFile.objects.filter(meeting=meeting, organization=meeting.organization).select_related("uploaded_by")
        return Response(MeetingFileSerializer(files, many=True, context={"request": request}).data)

    def post(self, request, pk):
        meeting = self.get_meeting(request, pk)
        if not (request.user.is_super_admin or request.user.is_org_manager or meeting.created_by_id == request.user.id):
            return Response({"detail": "You do not have permission to modify this meeting."}, status=status.HTTP_403_FORBIDDEN)
        serializer = MeetingFileUploadSerializer(data=request.data, context={"request": request, "meeting": meeting})
        serializer.is_valid(raise_exception=True)
        meeting_file = serializer.save()
        return Response(MeetingFileSerializer(meeting_file, context={"request": request}).data, status=status.HTTP_201_CREATED)


class MeetingFileDeleteAPIView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMeetingUser, CanManageMeetingObject]

    def delete(self, request, pk, file_id):
        meeting = get_object_or_404(scoped_meetings(request.user), pk=pk)
        self.check_object_permissions(request, meeting)
        if not (request.user.is_super_admin or request.user.is_org_manager or meeting.created_by_id == request.user.id):
            return Response({"detail": "You do not have permission to modify this meeting."}, status=status.HTTP_403_FORBIDDEN)
        meeting_file = get_object_or_404(MeetingFile, pk=file_id, meeting=meeting, organization=meeting.organization)
        meeting_file.file.delete(save=False)
        meeting_file.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeetingFileDownloadAPIView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMeetingUser]

    def get(self, request, pk, file_id):
        meeting = get_object_or_404(scoped_meetings(request.user), pk=pk)
        meeting_file = get_object_or_404(MeetingFile, pk=file_id, meeting=meeting, organization=meeting.organization)
        if not meeting_file.file:
            raise Http404("File not found.")
        try:
            fh = meeting_file.file.open("rb")
        except FileNotFoundError as exc:
            raise Http404("File not found.") from exc
        return FileResponse(fh, as_attachment=True, filename=meeting_file.original_name)
