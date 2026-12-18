import csv
import json
from django.http import HttpResponse, JsonResponse
from django.views import View
from django.views.generic import TemplateView
from apps.core.mixins import RolePermissionRequiredMixin
from apps.officials.services import get_active_signatories
from apps.reports.services import (
    get_age_group_stats,
    get_fee_collection_summary,
    get_requests_by_certificate_stats,
    get_sex_breakdown_stats,
    get_zone_population_stats,
)
from apps.residents.models import Resident, Zone
from apps.residents.services import build_residents_csv_response, filter_residents_queryset


class ReportsOverviewView(RolePermissionRequiredMixin, TemplateView):
    required_permission = "reports.view"
    template_name = "reports/overview.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["residents"] = filter_residents_queryset(self.request.GET, archived=False)[:100]
        ctx["zones"] = Zone.objects.all()
        ctx["civil_statuses"] = Resident.CivilStatus.choices
        ctx["filters"] = self.request.GET
        ctx["zone_chart_json"] = json.dumps(get_zone_population_stats())
        ctx["requests_chart_json"] = json.dumps(get_requests_by_certificate_stats())
        ctx["sex_chart_json"] = json.dumps(get_sex_breakdown_stats())
        ctx["age_chart_json"] = json.dumps(get_age_group_stats())
        return ctx


class PrintableDemographicReportView(RolePermissionRequiredMixin, TemplateView):
    required_permission = "reports.view"
    template_name = "reports/print_report.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["residents"] = filter_residents_queryset(self.request.GET, archived=False)
        ctx["signatories"] = get_active_signatories()
        ctx["filters"] = {k: v for k, v in self.request.GET.items() if v}
        return ctx


class ReportCSVExportView(RolePermissionRequiredMixin, View):
    required_permission = "reports.view"

    def get(self, request):
        qs = filter_residents_queryset(request.GET, archived=False)
        return build_residents_csv_response(qs, filename="barangay_buaya_demographic_report.csv")


class AnalyticsJSONView(RolePermissionRequiredMixin, View):
    """Protected JSON endpoint for live analytics charts."""

    required_permission = "reports.view"

    def get(self, request):
        return JsonResponse(
            {
                "zones": get_zone_population_stats(),
                "requests_by_certificate": get_requests_by_certificate_stats(),
                "sex_breakdown": get_sex_breakdown_stats(),
                "age_groups": get_age_group_stats(),
            }
        )


class FeeCollectionReportView(RolePermissionRequiredMixin, TemplateView):
    required_permission = "reports.view"
    template_name = "reports/collections.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["summary"] = get_fee_collection_summary()
        return ctx


class FeeCollectionCSVView(RolePermissionRequiredMixin, View):
    required_permission = "reports.view"

    def get(self, request):
        summary = get_fee_collection_summary()
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="barangay_buaya_fee_collections.csv"'
        writer = csv.writer(response)
        writer.writerow(["OR Number", "Tracking Code", "Applicant", "Certificate Type", "Amount Paid (PHP)", "Claimed Date", "Processed By"])
        for req in summary["ledger"]:
            writer.writerow(
                [
                    req.or_number or "N/A",
                    req.tracking_code,
                    req.full_name,
                    req.certificate_type.name,
                    f"{req.amount_paid:.2f}",
                    req.claimed_at.strftime("%Y-%m-%d %H:%M") if req.claimed_at else "",
                    req.processed_by.full_name if req.processed_by_id else "",
                ]
            )
        return response
