from django.urls import path
from . import views
app_name = 'reports'
urlpatterns = [
    path('meeting/<uuid:meeting_id>/pdf/', views.meeting_pdf_report, name='meeting_pdf'),
    path('meeting/<uuid:meeting_id>/docx/', views.meeting_docx_report, name='meeting_docx'),
]
