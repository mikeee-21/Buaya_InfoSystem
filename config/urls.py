"""Root URL configuration for Barangay Buaya Information System."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", include("apps.core.urls")),
    path("", include("apps.accounts.urls")),
    path("", include("apps.residents.urls")),
    path("", include("apps.officials.urls")),
    path("", include("apps.documents.urls")),
    path("", include("apps.announcements.urls")),
    path("", include("apps.events.urls")),
    path("", include("apps.feedback.urls")),
    path("", include("apps.blotter.urls")),
    path("", include("apps.reports.urls")),
    path("audit/", include("apps.audit.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
