from django.urls import path
from . import api_views, views

app_name = 'analysis'

urlpatterns = [
    path('transcript/<uuid:transcript_id>/', views.transcript_analysis_view, name='transcript_analysis'),
    path('jobs/<uuid:job_id>/', views.job_detail_view, name='job_detail'),
    path('jobs/<uuid:job_id>/retry/', views.retry_job_view, name='job_retry'),
    path('jobs/<uuid:job_id>/summary/', views.summary_view, name='summary'),
    path('jobs/<uuid:job_id>/decisions/', views.decisions_review_view, name='decisions_review'),
    path('jobs/<uuid:job_id>/action-items/', views.action_items_review_view, name='action_items_review'),

    # API
    path('api/transcripts/<uuid:transcript_id>/start/', api_views.StartAnalysisAPIView.as_view(), name='api_start'),
    path('api/jobs/<uuid:job_id>/', api_views.JobStatusAPIView.as_view(), name='api_job_status'),
    path('api/jobs/<uuid:job_id>/retry/', api_views.RetryAnalysisAPIView.as_view(), name='api_job_retry'),
    path('api/jobs/<uuid:job_id>/summary/', api_views.SummaryAPIView.as_view(), name='api_summary'),
    path('api/jobs/<uuid:job_id>/decisions/', api_views.DecisionsAPIView.as_view(), name='api_decisions'),
    path('api/decisions/<uuid:decision_id>/', api_views.DecisionUpdateAPIView.as_view(), name='api_decision_update'),
    path('api/jobs/<uuid:job_id>/action-items/', api_views.ActionItemsAPIView.as_view(), name='api_action_items'),
    path('api/action-items/<uuid:action_id>/', api_views.ActionItemUpdateAPIView.as_view(), name='api_action_item_update'),
    path('api/jobs/<uuid:job_id>/evidence/', api_views.EvidenceAPIView.as_view(), name='api_evidence'),
]
