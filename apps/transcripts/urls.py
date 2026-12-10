from django.urls import path

from . import api_views, views

app_name = "transcripts"

urlpatterns = [
    path("meeting/<uuid:meeting_id>/", views.meeting_transcription_view, name="meeting_transcription"),
    path("jobs/<uuid:job_id>/", views.job_detail_view, name="job_detail"),
    path("jobs/<uuid:job_id>/retry/", views.retry_job_view, name="job_retry"),
    path("<uuid:transcript_id>/", views.transcript_detail_view, name="transcript_detail"),
    path("<uuid:transcript_id>/edit/", views.transcript_edit_view, name="transcript_edit"),
    path("<uuid:transcript_id>/speakers/", views.speaker_assignment_view, name="speaker_assignment"),

    # API
    path("api/meetings/<uuid:meeting_id>/start/", api_views.StartTranscriptionAPIView.as_view(), name="api_start"),
    path("api/jobs/<uuid:job_id>/", api_views.JobDetailAPIView.as_view(), name="api_job_detail"),
    path("api/jobs/<uuid:job_id>/retry/", api_views.JobRetryAPIView.as_view(), name="api_job_retry"),
    path("api/transcripts/<uuid:transcript_id>/", api_views.TranscriptDetailAPIView.as_view(), name="api_transcript_detail"),
    path("api/transcripts/<uuid:transcript_id>/segments/", api_views.TranscriptSegmentsAPIView.as_view(), name="api_transcript_segments"),
    path("api/transcripts/<uuid:transcript_id>/speakers/", api_views.TranscriptSpeakersAPIView.as_view(), name="api_transcript_speakers"),
    path("api/segments/<uuid:segment_id>/", api_views.SegmentUpdateAPIView.as_view(), name="api_segment_update"),
    path("api/speakers/<uuid:speaker_id>/", api_views.SpeakerUpdateAPIView.as_view(), name="api_speaker_update"),
]
