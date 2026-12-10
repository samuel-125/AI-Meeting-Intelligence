from django.urls import path
from . import api_views, views
app_name = 'tasks'
urlpatterns = [
    path('', views.task_dashboard, name='dashboard'),
    path('create/', views.task_create, name='task_create'),
    path('<uuid:task_id>/', views.task_detail, name='task_detail'),
    path('<uuid:task_id>/edit/', views.task_edit, name='task_edit'),
    path('<uuid:task_id>/comment/', views.task_add_comment, name='task_add_comment'),
    path('<uuid:task_id>/status/', views.task_quick_status, name='task_quick_status'),
    path('convert/action-item/<uuid:action_item_id>/', views.convert_action_item, name='convert_action_item'),
    # API (backward compatible + extended)
    path('api/', api_views.TaskListCreateAPIView.as_view(), name='api_tasks'),
    path('api/dashboard/stats/', api_views.TaskDashboardStatsAPIView.as_view(), name='api_dashboard_stats'),
    path('api/<uuid:task_id>/', api_views.TaskDetailAPIView.as_view(), name='api_task_detail'),
    path('api/<uuid:task_id>/status/', api_views.TaskStatusAPIView.as_view(), name='api_task_status'),
    path('api/<uuid:task_id>/assign/', api_views.TaskAssignAPIView.as_view(), name='api_task_assign'),
    path('api/<uuid:task_id>/unassign/', api_views.TaskUnassignAPIView.as_view(), name='api_task_unassign'),
    path('api/<uuid:task_id>/comments/', api_views.TaskCommentsAPIView.as_view(), name='api_task_comments'),
    path('api/<uuid:task_id>/history/', api_views.TaskHistoryAPIView.as_view(), name='api_task_history'),
    path('api/convert/action-item/<uuid:action_item_id>/', api_views.ConvertActionItemAPIView.as_view(), name='api_convert_action_item'),
]
