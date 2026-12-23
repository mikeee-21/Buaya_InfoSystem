from django.urls import path
from apps.blotter import views

app_name = "blotter"

urlpatterns = [
    # Public citizen incident reporting & tracking
    path("incidents/report/", views.PublicIncidentReportCreateView.as_view(), name="public_report"),
    path("incidents/track/", views.PublicIncidentTrackView.as_view(), name="public_track"),

    # Admin citizen incident report management
    path("admin-portal/incidents/", views.IncidentReportListView.as_view(), name="incident_list"),
    path("admin-portal/incidents/new/", views.IncidentReportCreateAdminView.as_view(), name="incident_create_admin"),
    path("admin-portal/incidents/<int:pk>/", views.IncidentReportReviewView.as_view(), name="incident_review"),
    path("admin-portal/incidents/settings/", views.IncidentSettingsView.as_view(), name="incident_settings"),
    path("admin-portal/incidents/types/<int:pk>/edit/", views.IncidentTypeUpdateView.as_view(), name="incident_type_edit"),
    path("admin-portal/incidents/types/<int:pk>/toggle/", views.IncidentTypeToggleArchiveView.as_view(), name="incident_type_toggle"),
    path("admin-portal/incidents/severities/<int:pk>/edit/", views.SeverityLevelUpdateView.as_view(), name="severity_edit"),
    path("admin-portal/incidents/severities/<int:pk>/toggle/", views.SeverityLevelToggleArchiveView.as_view(), name="severity_toggle"),

    # Admin official Katarungang Pambarangay blotter cases
    path("admin-portal/blotter/", views.BlotterListView.as_view(), name="list"),
    path("admin-portal/blotter/new/", views.BlotterCreateView.as_view(), name="create"),
    path("admin-portal/blotter/<int:pk>/", views.BlotterDetailView.as_view(), name="detail"),
    path("admin-portal/blotter/<int:pk>/edit/", views.BlotterUpdateView.as_view(), name="edit"),
]
