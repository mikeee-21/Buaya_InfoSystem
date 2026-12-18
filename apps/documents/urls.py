from django.urls import path
from apps.documents import views

app_name = "documents"

urlpatterns = [
    # Public citizen document services
    path("documents/request/", views.PublicDocumentRequestCreateView.as_view(), name="public_request"),
    path("documents/receipt/<str:tracking_code>/", views.PublicRequestReceiptView.as_view(), name="public_request_receipt"),
    path("documents/track/", views.PublicRequestTrackView.as_view(), name="public_track"),
    path("documents/verify/<uuid:token>/", views.PublicCertificateVerifyView.as_view(), name="public_verify"),
    # Admin document workflow
    path("admin-portal/documents/", views.DocumentManagementHubView.as_view(), name="admin_hub"),
    path("admin-portal/documents/export-csv/", views.DocumentRequestExportCSVView.as_view(), name="export_csv"),
    path("admin-portal/documents/certificates/<int:pk>/edit/", views.CertificateTypeUpdateView.as_view(), name="cert_edit"),
    path("admin-portal/documents/certificates/<int:pk>/delete/", views.CertificateTypeDeleteView.as_view(), name="cert_delete"),
    path("admin-portal/documents/pending/", views.PendingRequestListView.as_view(), name="pending_list"),
    path("admin-portal/documents/approved/", views.ApprovedRequestListView.as_view(), name="approved_list"),
    path("admin-portal/documents/claimed/", views.ClaimedTrackerListView.as_view(), name="claimed_tracker"),
    path("admin-portal/documents/<int:pk>/review/", views.RequestReviewView.as_view(), name="review"),
    path("admin-portal/documents/<int:pk>/claim/", views.MarkRequestClaimedView.as_view(), name="mark_claimed"),
    path("admin-portal/documents/<int:pk>/print/", views.PrintCertificateView.as_view(), name="print_certificate"),
]
