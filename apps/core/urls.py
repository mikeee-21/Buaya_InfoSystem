from django.urls import path
from apps.core import views

app_name = "core"

urlpatterns = [
    path("", views.PublicHomeView.as_view(), name="home"),
    path("barangay-profile/", views.PublicBarangayProfileView.as_view(), name="barangay_profile_public"),
    path("admin-portal/barangay-profile/", views.AdminBarangayProfileView.as_view(), name="admin_barangay_profile"),
    path(
        "superadmin/barangay-profile/",
        views.SuperAdminBarangayProfileEditView.as_view(),
        name="superadmin_barangay_profile_edit",
    ),
]
