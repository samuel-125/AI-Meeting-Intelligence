"""
Root URL configuration for Meeting Intelligence.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("meetings/", include("apps.meetings.urls")),
    path("transcripts/", include("apps.transcripts.urls")),
    path("analysis/", include("apps.analysis.urls")),
    path("", include("apps.dashboard.urls")),
    # App routes will be added as modules are implemented.
    path("tasks/", include("apps.tasks.urls")),
    # path("decisions/", include("apps.decisions.urls")),
    path("reports/", include("apps.reports.urls")),
    path("notifications/", include("apps.notifications.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
