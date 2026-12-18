from django.urls import path
from apps.accounts import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.StaffLoginView.as_view(), name="login"),
    path("register/", views.ResidentRegisterView.as_view(), name="resident_register"),
    path("resident-portal/", views.ResidentPortalView.as_view(), name="resident_portal"),
    path("logout/", views.StaffLogoutView.as_view(), name="logout"),
    path("portal-redirect/", views.PostLoginRedirectView.as_view(), name="post_login_redirect"),
    path("admin-portal/", views.AdminDashboardPlaceholderView.as_view(), name="admin_dashboard"),
    path("account/profile/", views.SelfProfileView.as_view(), name="profile"),
    # Super Admin Console
    path("superadmin/", views.SuperAdminDashboardView.as_view(), name="superadmin_dashboard"),
    path("superadmin/admins/", views.SuperAdminUserListView.as_view(), name="admin_list"),
    path("superadmin/admins/create/", views.SuperAdminUserCreateView.as_view(), name="admin_create"),
    path("superadmin/admins/<int:pk>/edit/", views.SuperAdminUserEditView.as_view(), name="admin_edit"),
    path("superadmin/admins/<int:pk>/toggle-status/", views.SuperAdminToggleUserStatusView.as_view(), name="admin_toggle_status"),
    path("superadmin/admins/<int:pk>/unlock/", views.SuperAdminUnlockUserView.as_view(), name="admin_unlock"),
    path("superadmin/roles/", views.SuperAdminRoleListView.as_view(), name="role_list"),
    path("superadmin/roles/create/", views.SuperAdminRoleCreateView.as_view(), name="role_create"),
    path("superadmin/roles/<int:pk>/edit/", views.SuperAdminRoleEditView.as_view(), name="role_edit"),
]
