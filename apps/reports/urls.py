from django.urls import path
from apps.reports import views

app_name = "reports"

urlpatterns = [
    path("admin-portal/reports/", views.ReportsOverviewView.as_view(), name="overview"),
    path("admin-portal/reports/print/", views.PrintableDemographicReportView.as_view(), name="print_report"),
    path("admin-portal/reports/export-csv/", views.ReportCSVExportView.as_view(), name="export_csv"),
    path("admin-portal/reports/collections/", views.FeeCollectionReportView.as_view(), name="collections"),
    path("admin-portal/reports/collections/export-csv/", views.FeeCollectionCSVView.as_view(), name="collections_csv"),
    path("admin-portal/reports/api/analytics/", views.AnalyticsJSONView.as_view(), name="analytics_json"),
]
