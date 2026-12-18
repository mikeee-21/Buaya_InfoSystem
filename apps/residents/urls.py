from django.urls import path
from apps.residents import views

app_name = "residents"

urlpatterns = [
    path("admin-portal/residents/", views.ResidentListView.as_view(), name="list"),
    path("admin-portal/residents/archived/", views.ArchivedResidentListView.as_view(), name="archived_list"),
    path("admin-portal/residents/add/", views.ResidentCreateView.as_view(), name="create"),
    path("admin-portal/residents/export-csv/", views.ResidentExportCSVView.as_view(), name="export_csv"),
    path("admin-portal/residents/search-voters/", views.VoterSearchAutocompleteView.as_view(), name="search_voters"),
    path("admin-portal/residents/<int:pk>/", views.ResidentDetailView.as_view(), name="detail"),
    path("admin-portal/residents/<int:pk>/id-card/", views.ResidentIDCardPrintView.as_view(), name="id_card"),
    path("admin-portal/residents/<int:pk>/edit/", views.ResidentUpdateView.as_view(), name="edit"),
    path("admin-portal/residents/<int:pk>/toggle-status/", views.ResidentToggleStatusView.as_view(), name="toggle_status"),
    path("admin-portal/residents/<int:pk>/archive/", views.ResidentArchiveView.as_view(), name="archive"),
    path("admin-portal/residents/<int:pk>/restore/", views.ResidentRestoreView.as_view(), name="restore"),
    # Households
    path("admin-portal/households/", views.HouseholdListView.as_view(), name="household_list"),
    path("admin-portal/households/add/", views.HouseholdCreateView.as_view(), name="household_create"),
    path("admin-portal/households/<int:pk>/", views.HouseholdDetailView.as_view(), name="household_detail"),
    path("admin-portal/households/<int:pk>/edit/", views.HouseholdUpdateView.as_view(), name="household_edit"),
    path("admin-portal/households/<int:pk>/members/add/", views.HouseholdAddMemberView.as_view(), name="household_add_member"),
    path("admin-portal/households/<int:pk>/members/<int:resident_pk>/remove/", views.HouseholdRemoveMemberView.as_view(), name="household_remove_member"),
    path("admin-portal/households/<int:pk>/members/<int:resident_pk>/set-head/", views.HouseholdSetHeadView.as_view(), name="household_set_head"),
    # Zones / Puroks
    path("admin-portal/zones/", views.ZoneManagementView.as_view(), name="zone_management"),
    path("admin-portal/zones/<int:pk>/edit/", views.ZoneUpdateView.as_view(), name="zone_edit"),
    path("admin-portal/zones/<int:pk>/delete/", views.ZoneDeleteView.as_view(), name="zone_delete"),
    path("admin-portal/zones/print/", views.ZonePrintReportView.as_view(), name="zone_print"),
]
