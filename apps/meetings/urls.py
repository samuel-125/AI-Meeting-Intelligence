from django.urls import path

from . import api_views, views

app_name = "meetings"

urlpatterns = [
    # HTML views
    path("", views.meeting_list_view, name="meeting_list"),
    path("calendar/", views.meeting_calendar_view, name="meeting_calendar"),
    path("create/", views.meeting_create_view, name="meeting_create"),
    path("<uuid:pk>/", views.meeting_detail_view, name="meeting_detail"),
    path("<uuid:pk>/edit/", views.meeting_edit_view, name="meeting_edit"),
    path("<uuid:pk>/delete/", views.meeting_delete_view, name="meeting_delete"),

    path("<uuid:pk>/participants/add/", views.participant_add_view, name="participant_add"),
    path("<uuid:pk>/participants/<uuid:participant_id>/remove/", views.participant_remove_view, name="participant_remove"),

    path("<uuid:pk>/files/upload/", views.meeting_file_upload_view, name="file_upload"),
    path("<uuid:pk>/files/<uuid:file_id>/download/", views.meeting_file_download_view, name="file_download"),
    path("<uuid:pk>/files/<uuid:file_id>/delete/", views.meeting_file_delete_view, name="file_delete"),

    # API endpoints
    path("api/", api_views.MeetingListCreateAPIView.as_view(), name="api_meeting_list_create"),
    path("api/<uuid:pk>/", api_views.MeetingDetailAPIView.as_view(), name="api_meeting_detail"),
    path("api/<uuid:pk>/participants/", api_views.MeetingParticipantListCreateAPIView.as_view(), name="api_participants"),
    path("api/<uuid:pk>/participants/<uuid:participant_id>/", api_views.MeetingParticipantDeleteAPIView.as_view(), name="api_participant_delete"),
    path("api/<uuid:pk>/files/", api_views.MeetingFileListUploadAPIView.as_view(), name="api_files"),
    path("api/<uuid:pk>/files/<uuid:file_id>/", api_views.MeetingFileDeleteAPIView.as_view(), name="api_file_delete"),
    path("api/<uuid:pk>/files/<uuid:file_id>/download/", api_views.MeetingFileDownloadAPIView.as_view(), name="api_file_download"),
]
