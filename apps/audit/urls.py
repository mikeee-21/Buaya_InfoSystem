from django.urls import path
from apps.audit import views

app_name = "audit"

urlpatterns = [
    path("admin/", views.AdminAuditLogListView.as_view(), name="admin_list"),
    path("superadmin/", views.SuperAdminAuditLogListView.as_view(), name="superadmin_list"),
]
