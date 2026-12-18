from django.urls import path
from apps.officials import views

app_name = "officials"

urlpatterns = [
    path("officials/", views.PublicOfficialsDirectoryView.as_view(), name="public_directory"),
    path("admin-portal/positions/", views.PositionListView.as_view(), name="position_list"),
    path("admin-portal/positions/<int:pk>/edit/", views.PositionEditView.as_view(), name="position_edit"),
    path("admin-portal/positions/<int:pk>/delete/", views.PositionDeleteView.as_view(), name="position_delete"),
    path("admin-portal/officials/", views.OfficialListView.as_view(), name="list"),
    path("admin-portal/officials/appoint/", views.OfficialCreateView.as_view(), name="create"),
    path("admin-portal/officials/<int:pk>/edit/", views.OfficialUpdateView.as_view(), name="edit"),
    path("admin-portal/officials/<int:pk>/end-term/", views.OfficialEndTermView.as_view(), name="end_term"),
    path("admin-portal/officials/end-term/", views.EndTermOfficialListView.as_view(), name="endterm_list"),
]
