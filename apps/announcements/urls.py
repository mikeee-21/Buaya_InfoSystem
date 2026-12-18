from django.urls import path
from apps.announcements import views

app_name = "announcements"

urlpatterns = [
    path("announcements/", views.PublicAnnouncementListView.as_view(), name="public_list"),
    path("announcements/<int:pk>/comment/", views.PublicCommentCreateView.as_view(), name="comment"),
    path("announcements/<int:pk>/like/", views.AnnouncementToggleLikeView.as_view(), name="toggle_like"),
    path("admin-portal/announcements/", views.AdminAnnouncementListView.as_view(), name="admin_list"),
    path("admin-portal/announcements/<int:pk>/edit/", views.AdminAnnouncementUpdateView.as_view(), name="admin_edit"),
    path("admin-portal/announcements/<int:pk>/delete/", views.AdminAnnouncementDeleteView.as_view(), name="admin_delete"),
    path("admin-portal/announcements/comments/<int:pk>/delete/", views.AdminCommentDeleteView.as_view(), name="comment_delete"),
]
