from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView
from apps.audit.models import AuditLog
from apps.audit.services import log_activity
from apps.blotter.forms import (
    AdminIncidentReportForm,
    BlotterCaseForm,
    ConvertToBlotterForm,
    IncidentReviewForm,
    IncidentTypeForm,
    PublicIncidentReportForm,
    SeverityLevelForm,
)
from apps.blotter.models import BlotterCase, IncidentReport, IncidentType, SeverityLevel
from apps.blotter.services import (
    convert_incident_to_blotter,
    guess_blotter_incident_type,
    send_incident_status_email,
)
from apps.core.mixins import RolePermissionRequiredMixin
from apps.residents.models import Zone


# ==================== PUBLIC INCIDENT REPORTING & TRACKING ====================


class PublicIncidentReportCreateView(View):
    """Citizen incident reporting form (open to guests & logged-in residents)."""

    template_name = "blotter/public_report_form.html"

    def _initial_for_user(self, user) -> dict:
        if not user.is_authenticated:
            return {}
        initial = {
            "reporter_name": user.full_name,
            "reporter_email": user.email,
            "reporter_contact": getattr(user, "contact_number", "") or "",
        }
        resident = getattr(user, "resident_profile", None)
        if resident is not None:
            initial["reporter_name"] = resident.full_name
            initial["reporter_contact"] = resident.contact_number or initial["reporter_contact"]
            initial["zone"] = resident.zone_id
        return initial

    def _has_active_lookups(self) -> bool:
        return IncidentType.objects.filter(is_active=True).exists() and SeverityLevel.objects.filter(is_active=True).exists()

    def get(self, request):
        form = PublicIncidentReportForm(initial=self._initial_for_user(request.user))
        return render(request, self.template_name, {"form": form, "has_lookups": self._has_active_lookups()})

    def post(self, request):
        form = PublicIncidentReportForm(request.POST, request.FILES)
        if form.is_valid():
            report = form.save(commit=False)
            if request.user.is_authenticated:
                report.submitted_by = request.user
                resident = getattr(request.user, "resident_profile", None)
                if resident is not None:
                    report.reporter_resident = resident
            report.status = IncidentReport.Status.PENDING
            report.save()
            send_incident_status_email(report, is_new=True)
            log_activity(
                actor=request.user if request.user.is_authenticated else None,
                action_type=AuditLog.ActionType.CREATE,
                target_table="blotter_incidentreport",
                reference_id=report.pk,
                description=f"Citizen submitted incident report {report.tracking_code} ({report.incident_type.name}).",
                request=request,
            )
            return render(request, "blotter/public_report_success.html", {"report": report})
        return render(request, self.template_name, {"form": form, "has_lookups": self._has_active_lookups()})


class PublicIncidentTrackView(TemplateView):
    """Public live progress lookup by tracking code (e.g., INC-2026-XXXXXX)."""

    template_name = "blotter/public_track.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        code = (self.request.GET.get("code") or "").strip().upper()
        ctx["code"] = code
        ctx["searched"] = bool(code)
        ctx["report"] = None
        if code:
            ctx["report"] = (
                IncidentReport.objects.select_related("incident_type", "severity", "zone", "blotter_case")
                .filter(tracking_code__iexact=code)
                .first()
            )
        return ctx


# ==================== ADMIN OFFICIAL BLOTTER CASES ====================


class BlotterListView(RolePermissionRequiredMixin, ListView):
    required_permission = "blotter.manage"
    model = BlotterCase
    template_name = "blotter/blotter_list.html"
    context_object_name = "cases"
    paginate_by = 15

    def get_queryset(self):
        qs = BlotterCase.objects.select_related(
            "complainant_resident", "respondent_resident", "recorded_by", "source_incident_report"
        )
        q = (self.request.GET.get("q") or "").strip()
        status = (self.request.GET.get("status") or "").strip()
        if q:
            qs = qs.filter(
                Q(case_number__icontains=q)
                | Q(complainant_name__icontains=q)
                | Q(respondent_name__icontains=q)
                | Q(incident_location__icontains=q)
            )
        if status == "open":
            qs = qs.filter(status__in=BlotterCase.OPEN_STATUSES)
        elif status in {s[0] for s in BlotterCase.Status.choices}:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = (self.request.GET.get("q") or "").strip()
        ctx["selected_status"] = (self.request.GET.get("status") or "").strip()
        ctx["status_choices"] = BlotterCase.Status.choices
        ctx["summary"] = BlotterCase.objects.aggregate(
            total=Count("id"),
            open_cases=Count("id", filter=Q(status__in=BlotterCase.OPEN_STATUSES)),
            settled=Count("id", filter=Q(status=BlotterCase.Status.SETTLED)),
            escalated=Count("id", filter=Q(status=BlotterCase.Status.ESCALATED)),
        )
        return ctx


class BlotterCreateView(RolePermissionRequiredMixin, CreateView):
    required_permission = "blotter.manage"
    model = BlotterCase
    form_class = BlotterCaseForm
    template_name = "blotter/blotter_form.html"
    success_url = reverse_lazy("blotter:list")

    def form_valid(self, form):
        form.instance.recorded_by = self.request.user
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.CREATE,
            target_table="blotter_blottercase",
            reference_id=self.object.pk,
            description=f"Filed blotter case {self.object.case_number} (Respondent: {self.object.respondent_name}).",
            request=self.request,
        )
        messages.success(self.request, f"Blotter case {self.object.case_number} recorded.")
        return response


class BlotterDetailView(RolePermissionRequiredMixin, DetailView):
    required_permission = "blotter.manage"
    model = BlotterCase
    template_name = "blotter/blotter_detail.html"
    context_object_name = "case"

    def get_queryset(self):
        return BlotterCase.objects.select_related(
            "complainant_resident", "respondent_resident", "recorded_by", "source_incident_report"
        )


class BlotterUpdateView(RolePermissionRequiredMixin, UpdateView):
    required_permission = "blotter.manage"
    model = BlotterCase
    form_class = BlotterCaseForm
    template_name = "blotter/blotter_form.html"

    def get_success_url(self):
        return reverse_lazy("blotter:detail", kwargs={"pk": self.object.pk})

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="blotter_blottercase",
            reference_id=self.object.pk,
            description=f"Updated blotter case {self.object.case_number} (Status: {self.object.get_status_display()}).",
            request=self.request,
        )
        messages.success(self.request, f"Blotter case {self.object.case_number} updated.")
        return response


# ==================== ADMIN CITIZEN INCIDENT REPORTS ====================


class IncidentReportListView(RolePermissionRequiredMixin, ListView):
    required_permission = "blotter.manage"
    model = IncidentReport
    template_name = "blotter/incident_list.html"
    context_object_name = "reports"
    paginate_by = 15

    def get_queryset(self):
        qs = IncidentReport.objects.select_related(
            "incident_type", "severity", "zone", "reporter_resident", "blotter_case"
        )
        q = (self.request.GET.get("q") or "").strip()
        status = (self.request.GET.get("status") or "").strip()
        severity_id = (self.request.GET.get("severity") or "").strip()
        type_id = (self.request.GET.get("type") or "").strip()
        zone_id = (self.request.GET.get("zone") or "").strip()

        if q:
            qs = qs.filter(
                Q(tracking_code__icontains=q)
                | Q(reporter_name__icontains=q)
                | Q(respondent_name__icontains=q)
                | Q(incident_location__icontains=q)
                | Q(narrative__icontains=q)
            )
        if status == "critical":
            qs = qs.filter(severity__is_critical=True, status__in=IncidentReport.ACTIVE_STATUSES)
        elif status in {s[0] for s in IncidentReport.Status.choices}:
            qs = qs.filter(status=status)
        if severity_id.isdigit():
            qs = qs.filter(severity_id=int(severity_id))
        if type_id.isdigit():
            qs = qs.filter(incident_type_id=int(type_id))
        if zone_id.isdigit():
            qs = qs.filter(zone_id=int(zone_id))
        return qs.order_by("-created_at")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = (self.request.GET.get("q") or "").strip()
        ctx["selected_status"] = (self.request.GET.get("status") or "").strip()
        ctx["selected_severity"] = (self.request.GET.get("severity") or "").strip()
        ctx["selected_type"] = (self.request.GET.get("type") or "").strip()
        ctx["selected_zone"] = (self.request.GET.get("zone") or "").strip()
        ctx["status_choices"] = IncidentReport.Status.choices
        ctx["severity_levels"] = SeverityLevel.objects.filter(is_active=True).order_by("sort_order", "name")
        ctx["incident_types"] = IncidentType.objects.filter(is_active=True).order_by("sort_order", "name")
        ctx["zones"] = Zone.objects.all().order_by("name")
        ctx["summary"] = IncidentReport.objects.aggregate(
            total=Count("id"),
            pending=Count("id", filter=Q(status=IncidentReport.Status.PENDING)),
            verified=Count("id", filter=Q(status=IncidentReport.Status.VERIFIED)),
            resolved=Count("id", filter=Q(status=IncidentReport.Status.RESOLVED)),
            critical=Count(
                "id",
                filter=Q(severity__is_critical=True, status__in=IncidentReport.ACTIVE_STATUSES),
            ),
        )
        return ctx


class IncidentReportCreateAdminView(RolePermissionRequiredMixin, CreateView):
    required_permission = "blotter.manage"
    model = IncidentReport
    form_class = AdminIncidentReportForm
    template_name = "blotter/incident_admin_form.html"
    success_url = reverse_lazy("blotter:incident_list")

    def form_valid(self, form):
        report = form.save(commit=False)
        report.status = IncidentReport.Status.VERIFIED
        report.is_admin_filed = True
        report.reviewed_by = self.request.user
        report.save()
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.CREATE,
            target_table="blotter_incidentreport",
            reference_id=report.pk,
            description=f"Filed walk-in/staff incident report {report.tracking_code} ({report.incident_type.name}).",
            request=self.request,
        )
        messages.success(self.request, f"Incident report {report.tracking_code} filed and marked Verified.")
        return redirect("blotter:incident_review", pk=report.pk)


class IncidentReportReviewView(RolePermissionRequiredMixin, View):
    required_permission = "blotter.manage"
    template_name = "blotter/incident_review.html"

    def _get_report(self, pk: int) -> IncidentReport:
        return get_object_or_404(
            IncidentReport.objects.select_related(
                "incident_type",
                "severity",
                "zone",
                "reporter_resident",
                "respondent_resident",
                "reviewed_by",
                "blotter_case",
            ),
            pk=pk,
        )

    def _build_convert_form(self, report: IncidentReport, data=None) -> ConvertToBlotterForm:
        if data is not None:
            return ConvertToBlotterForm(data)
        return ConvertToBlotterForm(
            initial={
                "blotter_incident_type": guess_blotter_incident_type(report.incident_type.name),
                "complainant_name": report.reporter_name,
                "respondent_name": report.respondent_name or "",
                "respondent_alias": report.respondent_alias or "",
            }
        )

    def get(self, request, pk):
        report = self._get_report(pk)
        return render(
            request,
            self.template_name,
            {
                "report": report,
                "review_form": IncidentReviewForm(instance=report),
                "convert_form": self._build_convert_form(report),
            },
        )

    def post(self, request, pk):
        report = self._get_report(pk)
        action = request.POST.get("form_action", "update")

        if action == "convert":
            if report.blotter_case_id:
                messages.info(request, f"Already converted to Blotter Case {report.blotter_case.case_number}.")
                return redirect("blotter:incident_review", pk=report.pk)
            convert_form = self._build_convert_form(report, request.POST)
            if convert_form.is_valid():
                cd = convert_form.cleaned_data
                case = convert_incident_to_blotter(
                    report=report,
                    actor=request.user,
                    blotter_incident_type=cd["blotter_incident_type"],
                    complainant_name=cd["complainant_name"],
                    respondent_name=cd["respondent_name"],
                    respondent_alias=cd["respondent_alias"],
                    witnesses=cd["witnesses"],
                    actions_taken=cd["actions_taken"],
                    hearing_date=cd["hearing_date"],
                )
                send_incident_status_email(report, is_new=False)
                log_activity(
                    actor=request.user,
                    action_type=AuditLog.ActionType.UPDATE,
                    target_table="blotter_incidentreport",
                    reference_id=report.pk,
                    description=f"Converted incident {report.tracking_code} into Official Blotter {case.case_number}.",
                    request=request,
                )
                messages.success(
                    request,
                    f"Incident {report.tracking_code} escalated to Official Blotter Case {case.case_number}.",
                )
                return redirect("blotter:detail", pk=case.pk)
            return render(
                request,
                self.template_name,
                {
                    "report": report,
                    "review_form": IncidentReviewForm(instance=report),
                    "convert_form": convert_form,
                    "open_convert_panel": True,
                },
            )

        # Standard status / severity / remarks update
        if report.blotter_case_id:
            messages.warning(request, "This report has already been converted to an Official Blotter case.")
            return redirect("blotter:incident_review", pk=report.pk)

        review_form = IncidentReviewForm(request.POST, instance=report)
        if review_form.is_valid():
            old_status = report.status
            updated = review_form.save(commit=False)
            updated.reviewed_by = request.user
            if updated.status in (IncidentReport.Status.RESOLVED, IncidentReport.Status.DISMISSED):
                updated.resolved_at = updated.resolved_at or timezone.now()
            else:
                updated.resolved_at = None
            updated.save()
            if updated.status != old_status or updated.admin_remarks:
                send_incident_status_email(updated, is_new=False)
            log_activity(
                actor=request.user,
                action_type=AuditLog.ActionType.UPDATE,
                target_table="blotter_incidentreport",
                reference_id=updated.pk,
                description=f"Updated incident {updated.tracking_code} status to {updated.get_status_display()}.",
                request=request,
            )
            messages.success(request, f"Incident report {updated.tracking_code} updated.")
            return redirect("blotter:incident_review", pk=updated.pk)

        return render(
            request,
            self.template_name,
            {
                "report": report,
                "review_form": review_form,
                "convert_form": self._build_convert_form(report),
            },
        )


# ==================== INCIDENT CATEGORIES & SEVERITY SETTINGS ====================


class IncidentSettingsView(RolePermissionRequiredMixin, TemplateView):
    """Manage configurable Incident Categories & Severity Levels (soft-archive, never hard-delete)."""

    required_permission = "blotter.manage"
    template_name = "blotter/incident_settings.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["incident_types"] = (
            IncidentType.objects.annotate(report_count=Count("reports")).order_by("-is_active", "sort_order", "name")
        )
        ctx["severity_levels"] = (
            SeverityLevel.objects.annotate(report_count=Count("reports")).order_by("-is_active", "sort_order", "name")
        )
        ctx["type_form"] = kwargs.get("type_form") or IncidentTypeForm()
        ctx["severity_form"] = kwargs.get("severity_form") or SeverityLevelForm()
        return ctx

    def post(self, request):
        action = request.POST.get("form_action", "")
        if action == "add_type":
            form = IncidentTypeForm(request.POST)
            if form.is_valid():
                obj = form.save()
                log_activity(
                    actor=request.user,
                    action_type=AuditLog.ActionType.CREATE,
                    target_table="blotter_incidenttype",
                    reference_id=obj.pk,
                    description=f"Added incident category '{obj.name}'.",
                    request=request,
                )
                messages.success(request, f"Incident category '{obj.name}' added.")
                return redirect("blotter:incident_settings")
            return self.render_to_response(self.get_context_data(type_form=form))

        if action == "add_severity":
            form = SeverityLevelForm(request.POST)
            if form.is_valid():
                obj = form.save()
                log_activity(
                    actor=request.user,
                    action_type=AuditLog.ActionType.CREATE,
                    target_table="blotter_severitylevel",
                    reference_id=obj.pk,
                    description=f"Added severity level '{obj.name}'.",
                    request=request,
                )
                messages.success(request, f"Severity level '{obj.name}' added.")
                return redirect("blotter:incident_settings")
            return self.render_to_response(self.get_context_data(severity_form=form))

        messages.error(request, "Unrecognized action.")
        return redirect("blotter:incident_settings")


class IncidentTypeUpdateView(RolePermissionRequiredMixin, UpdateView):
    required_permission = "blotter.manage"
    model = IncidentType
    form_class = IncidentTypeForm
    template_name = "blotter/incident_lookup_edit.html"
    success_url = reverse_lazy("blotter:incident_settings")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["lookup_heading"] = f"Edit Incident Category — {self.object.name}"
        return ctx

    def form_valid(self, form):
        resp = super().form_valid(form)
        messages.success(self.request, f"Incident category '{self.object.name}' updated.")
        return resp


class IncidentTypeToggleArchiveView(RolePermissionRequiredMixin, View):
    required_permission = "blotter.manage"

    def post(self, request, pk):
        obj = get_object_or_404(IncidentType, pk=pk)
        obj.is_active = not obj.is_active
        obj.save(update_fields=["is_active"])
        state = "restored" if obj.is_active else "archived"
        messages.success(request, f"Incident category '{obj.name}' {state}.")
        return redirect(reverse("blotter:incident_settings"))


class SeverityLevelUpdateView(RolePermissionRequiredMixin, UpdateView):
    required_permission = "blotter.manage"
    model = SeverityLevel
    form_class = SeverityLevelForm
    template_name = "blotter/incident_lookup_edit.html"
    success_url = reverse_lazy("blotter:incident_settings")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["lookup_heading"] = f"Edit Severity Level — {self.object.name}"
        return ctx

    def form_valid(self, form):
        resp = super().form_valid(form)
        messages.success(self.request, f"Severity level '{self.object.name}' updated.")
        return resp


class SeverityLevelToggleArchiveView(RolePermissionRequiredMixin, View):
    required_permission = "blotter.manage"

    def post(self, request, pk):
        obj = get_object_or_404(SeverityLevel, pk=pk)
        obj.is_active = not obj.is_active
        obj.save(update_fields=["is_active"])
        state = "restored" if obj.is_active else "archived"
        messages.success(request, f"Severity level '{obj.name}' {state}.")
        return redirect(reverse("blotter:incident_settings"))
