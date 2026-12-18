from django.urls import path
from apps.feedback import views

app_name = "feedback"

urlpatterns = [
    path("feedback/", views.PublicFeedbackCreateView.as_view(), name="public_form"),
    path("admin-portal/feedback/", views.AdminFeedbackListView.as_view(), name="admin_inbox"),
    path("admin-portal/feedback/<int:pk>/read/", views.AdminFeedbackMarkReadView.as_view(), name="mark_read"),
]
