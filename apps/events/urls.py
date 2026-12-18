from django.urls import path
from apps.events import views

app_name = "events"

urlpatterns = [
    path("calendar/", views.PublicCalendarView.as_view(), name="public_calendar"),
    path("events/feed/", views.EventFeedJSONView.as_view(), name="feed"),
    path("admin-portal/calendar/", views.AdminCalendarView.as_view(), name="admin_calendar"),
    path("admin-portal/calendar/<int:pk>/edit/", views.AdminEventUpdateView.as_view(), name="admin_edit"),
    path("admin-portal/calendar/<int:pk>/reschedule/", views.AdminEventRescheduleView.as_view(), name="admin_reschedule"),
    path("admin-portal/calendar/<int:pk>/delete/", views.AdminEventDeleteView.as_view(), name="admin_delete"),
]
