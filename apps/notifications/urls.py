from django.urls import path
from . import views
app_name = 'notifications'
urlpatterns = [
    path('', views.notification_list, name='list'),
    path('<uuid:notification_id>/read/', views.mark_read, name='mark_read'),
    path('mark-all-read/', views.mark_all_read, name='mark_all_read'),
    path('<uuid:notification_id>/delete/', views.delete_notification, name='delete'),
]
