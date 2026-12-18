from django.urls import path
from apps.blotter import views

app_name = "blotter"

urlpatterns = [
    path("admin-portal/blotter/", views.BlotterListView.as_view(), name="list"),
    path("admin-portal/blotter/new/", views.BlotterCreateView.as_view(), name="create"),
    path("admin-portal/blotter/<int:pk>/", views.BlotterDetailView.as_view(), name="detail"),
    path("admin-portal/blotter/<int:pk>/edit/", views.BlotterUpdateView.as_view(), name="edit"),
]
