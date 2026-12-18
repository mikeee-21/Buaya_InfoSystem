from django.contrib import messages
from django.db.models import Count, ProtectedError, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView
from apps.audit.models import AuditLog
from apps.audit.services import log_activity
from apps.core.mixins import RolePermissionRequiredMixin
from apps.residents.forms import HouseholdForm, ResidentForm, ZoneForm
from apps.residents.models import Household, Resident, Zone
from apps.residents.services import build_residents_csv_response, filter_residents_queryset


class ResidentListView(RolePermissionRequiredMixin, ListView):
    required_permissions = ("residents.view", "residents.manage")
    model = Resident
    template_name = "residents/resident_list.html"
    context_object_name = "residents"
    paginate_by = 15

    def get_queryset(self):
        return filter_residents_queryset(self.request.GET, archived=False)

    def get_template_names(self):
        if self.request.headers.get("HX-Request"):
            return ["residents/partials/resident_table.html"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["zones"] = Zone.objects.all()
        ctx["total_active_count"] = Resident.objects.filter(is_archived=False).count()
        ctx["civil_statuses"] = Resident.CivilStatus.choices
        ctx["filters"] = self.request.GET
        return ctx


class ArchivedResidentListView(RolePermissionRequiredMixin, ListView):
    required_permissions = ("residents.view", "residents.manage")
    model = Resident
    template_name = "residents/resident_archived_list.html"
    context_object_name = "residents"
    paginate_by = 15

    def get_queryset(self):
        return filter_residents_queryset(self.request.GET, archived=True)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["filters"] = self.request.GET
        return ctx


class ResidentDetailView(RolePermissionRequiredMixin, DetailView):
    required_permissions = ("residents.view", "residents.manage")
    model = Resident
    template_name = "residents/resident_detail.html"
    context_object_name = "resident"

    def get_queryset(self):
        return Resident.objects.select_related("zone", "household", "created_by")


class ResidentIDCardPrintView(RolePermissionRequiredMixin, DetailView):
    """Printable CR80 Front & Back Barangay Buaya Resident ID Card with QR & dynamic signatory."""

    required_permissions = ("residents.view", "residents.manage")
    model = Resident
    template_name = "residents/resident_id_card.html"
    context_object_name = "resident"

    def get_queryset(self):
        return Resident.objects.select_related("zone", "household")

    def get_context_data(self, **kwargs):
        from apps.documents.services import generate_qr_data_uri
        from apps.officials.services import get_active_signatories

        ctx = super().get_context_data(**kwargs)
        id_code = f"BB-RES-{self.object.pk:05d}"
        ctx["resident_id_code"] = id_code
        ctx["qr_data_uri"] = generate_qr_data_uri(
            f"BARANGAY BUAYA RESIDENT ID | {id_code} | {self.object.full_name} | {self.object.zone.name}"
        )
        ctx["signatories"] = get_active_signatories()
        return ctx


# ==================== HOUSEHOLDS ====================


class HouseholdListView(RolePermissionRequiredMixin, ListView):
    required_permissions = ("residents.view", "residents.manage")
    model = Household
    template_name = "residents/household_list.html"
    context_object_name = "households"
    paginate_by = 15

    def get_queryset(self):
        qs = (
            Household.objects.select_related("zone", "household_head")
            .annotate(member_count=Count("members", filter=Q(members__is_archived=False)))
            .order_by("household_number")
        )
        q = (self.request.GET.get("q") or "").strip()
        zone_id = (self.request.GET.get("zone") or "").strip()
        income = (self.request.GET.get("income") or "").strip()
        if q:
            qs = qs.filter(
                Q(household_number__icontains=q)
                | Q(address__icontains=q)
                | Q(household_head__first_name__icontains=q)
                | Q(household_head__last_name__icontains=q)
            )
        if zone_id.isdigit():
            qs = qs.filter(zone_id=int(zone_id))
        if income:
            qs = qs.filter(income_bracket=income)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["zones"] = Zone.objects.all()
        ctx["income_choices"] = Household.IncomeBracket.choices
        ctx["filters"] = self.request.GET
        return ctx


class HouseholdCreateView(RolePermissionRequiredMixin, CreateView):
    required_permission = "residents.manage"
    model = Household
    form_class = HouseholdForm
    template_name = "residents/household_form.html"
    success_url = reverse_lazy("residents:household_list")

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        if self.object.household_head_id:
            Resident.objects.filter(pk=self.object.household_head_id).update(household=self.object)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.CREATE,
            target_table="residents_household",
            reference_id=self.object.pk,
            description=f"Created household '{self.object.household_number}' ({self.object.zone.name}).",
            request=self.request,
        )
        messages.success(self.request, f"Household {self.object.household_number} created.")
        return response


class HouseholdDetailView(RolePermissionRequiredMixin, DetailView):
    required_permissions = ("residents.view", "residents.manage")
    model = Household
    template_name = "residents/household_detail.html"
    context_object_name = "household"

    def get_queryset(self):
        return Household.objects.select_related("zone", "household_head").prefetch_related("members")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["active_members"] = self.object.members.filter(is_archived=False)
        ctx["available_residents"] = (
            Resident.objects.select_related("zone")
            .filter(is_archived=False)
            .exclude(household=self.object)
            .order_by("last_name", "first_name")
        )
        return ctx


class HouseholdAddMemberView(RolePermissionRequiredMixin, View):
    required_permission = "residents.manage"

    def post(self, request, pk):
        hh = get_object_or_404(Household, pk=pk)
        res_id = (request.POST.get("resident_id") or "").strip()
        if not res_id.isdigit():
            messages.error(request, "Please select a resident to add.")
            return redirect("residents:household_detail", pk=hh.pk)
        resident = get_object_or_404(Resident, pk=int(res_id), is_archived=False)
        resident.household = hh
        resident.save(update_fields=["household", "updated_at"])
        if not hh.household_head_id:
            hh.household_head = resident
            hh.save(update_fields=["household_head"])
        log_activity(
            actor=request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="residents_household",
            reference_id=hh.pk,
            description=f"Added {resident.full_name} to household {hh.household_number}.",
            request=request,
        )
        messages.success(request, f"{resident.full_name} added to household {hh.household_number}.")
        return redirect("residents:household_detail", pk=hh.pk)


class HouseholdRemoveMemberView(RolePermissionRequiredMixin, View):
    required_permission = "residents.manage"

    def post(self, request, pk, resident_pk):
        hh = get_object_or_404(Household, pk=pk)
        resident = get_object_or_404(Resident, pk=resident_pk, household=hh)
        resident.household = None
        resident.save(update_fields=["household", "updated_at"])
        if hh.household_head_id == resident.pk:
            hh.household_head = None
            hh.save(update_fields=["household_head"])
        log_activity(
            actor=request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="residents_household",
            reference_id=hh.pk,
            description=f"Removed {resident.full_name} from household {hh.household_number}.",
            request=request,
        )
        messages.success(request, f"{resident.full_name} removed from household {hh.household_number}.")
        return redirect("residents:household_detail", pk=hh.pk)


class HouseholdSetHeadView(RolePermissionRequiredMixin, View):
    required_permission = "residents.manage"

    def post(self, request, pk, resident_pk):
        hh = get_object_or_404(Household, pk=pk)
        resident = get_object_or_404(Resident, pk=resident_pk, household=hh, is_archived=False)
        hh.household_head = resident
        hh.save(update_fields=["household_head"])
        log_activity(
            actor=request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="residents_household",
            reference_id=hh.pk,
            description=f"Assigned {resident.full_name} as Head of Household {hh.household_number}.",
            request=request,
        )
        messages.success(request, f"{resident.full_name} is now Head of Household {hh.household_number}.")
        return redirect("residents:household_detail", pk=hh.pk)


class HouseholdUpdateView(RolePermissionRequiredMixin, UpdateView):
    required_permission = "residents.manage"
    model = Household
    form_class = HouseholdForm
    template_name = "residents/household_form.html"

    def get_success_url(self):
        return reverse_lazy("residents:household_detail", kwargs={"pk": self.object.pk})

    def form_valid(self, form):
        response = super().form_valid(form)
        if self.object.household_head_id:
            Resident.objects.filter(pk=self.object.household_head_id).update(household=self.object)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="residents_household",
            reference_id=self.object.pk,
            description=f"Updated household '{self.object.household_number}'.",
            request=self.request,
        )
        messages.success(self.request, f"Household {self.object.household_number} updated.")
        return response


class ResidentCreateView(RolePermissionRequiredMixin, CreateView):
    required_permission = "residents.manage"
    model = Resident
    form_class = ResidentForm
    template_name = "residents/resident_form.html"
    success_url = reverse_lazy("residents:list")

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.CREATE,
            target_table="residents_resident",
            reference_id=self.object.pk,
            description=f"Registered resident '{self.object.full_name}' ({self.object.zone.name}).",
            request=self.request,
        )
        messages.success(self.request, f"Resident '{self.object.full_name}' registered successfully.")
        return response


class ResidentUpdateView(RolePermissionRequiredMixin, UpdateView):
    required_permission = "residents.manage"
    model = Resident
    form_class = ResidentForm
    template_name = "residents/resident_form.html"

    def get_queryset(self):
        return Resident.objects.filter(is_archived=False)

    def get_success_url(self):
        return reverse_lazy("residents:detail", kwargs={"pk": self.object.pk})

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="residents_resident",
            reference_id=self.object.pk,
            description=f"Updated resident profile '{self.object.full_name}'.",
            request=self.request,
        )
        messages.success(self.request, f"Resident '{self.object.full_name}' updated.")
        return response


class ResidentToggleStatusView(RolePermissionRequiredMixin, View):
    required_permission = "residents.manage"

    def post(self, request, pk):
        resident = get_object_or_404(Resident, pk=pk, is_archived=False)
        resident.status = (
            Resident.Status.INACTIVE if resident.status == Resident.Status.ACTIVE else Resident.Status.ACTIVE
        )
        resident.save(update_fields=["status", "updated_at"])
        log_activity(
            actor=request.user,
            action_type=AuditLog.ActionType.STATUS,
            target_table="residents_resident",
            reference_id=resident.pk,
            description=f"Changed resident '{resident.full_name}' status to '{resident.status}'.",
            request=request,
        )
        messages.success(request, f"{resident.full_name} is now {resident.get_status_display()}.")
        return redirect(request.POST.get("next") or "residents:list")


class ResidentArchiveView(RolePermissionRequiredMixin, View):
    required_permission = "residents.manage"

    def post(self, request, pk):
        resident = get_object_or_404(Resident, pk=pk, is_archived=False)
        resident.is_archived = True
        resident.status = Resident.Status.INACTIVE
        resident.save(update_fields=["is_archived", "status", "updated_at"])
        log_activity(
            actor=request.user,
            action_type=AuditLog.ActionType.ARCHIVE,
            target_table="residents_resident",
            reference_id=resident.pk,
            description=f"Archived resident '{resident.full_name}'.",
            request=request,
        )
        messages.success(request, f"Resident '{resident.full_name}' moved to archive.")
        return redirect("residents:list")


class ResidentRestoreView(RolePermissionRequiredMixin, View):
    required_permission = "residents.manage"

    def post(self, request, pk):
        resident = get_object_or_404(Resident, pk=pk, is_archived=True)
        resident.is_archived = False
        resident.status = Resident.Status.ACTIVE
        resident.save(update_fields=["is_archived", "status", "updated_at"])
        log_activity(
            actor=request.user,
            action_type=AuditLog.ActionType.RESTORE,
            target_table="residents_resident",
            reference_id=resident.pk,
            description=f"Restored resident '{resident.full_name}' from archive.",
            request=request,
        )
        messages.success(request, f"Resident '{resident.full_name}' restored to active list.")
        return redirect("residents:archived_list")


class ResidentExportCSVView(RolePermissionRequiredMixin, View):
    required_permissions = ("residents.view", "residents.manage", "reports.view")

    def get(self, request):
        qs = filter_residents_queryset(request.GET, archived=False)
        return build_residents_csv_response(qs, filename="barangay_buaya_residents.csv")


class VoterSearchAutocompleteView(RolePermissionRequiredMixin, View):
    """JSON autocomplete for registered voters (used when appointing barangay officials)."""

    required_permissions = ("officials.manage", "residents.view")

    def get(self, request):
        q = (request.GET.get("q") or "").strip()
        if len(q) < 2:
            return JsonResponse({"results": []})
        voters = (
            Resident.objects.select_related("zone")
            .filter(is_archived=False, status=Resident.Status.ACTIVE, is_voter=True)
            .filter(Q(first_name__icontains=q) | Q(last_name__icontains=q))[:10]
        )
        return JsonResponse(
            {
                "results": [
                    {
                        "id": r.pk,
                        "full_name": r.full_name,
                        "zone": r.zone.name,
                        "age": r.age,
                        "contact": r.contact_number,
                    }
                    for r in voters
                ]
            }
        )


# ==================== ZONES / PUROKS ====================


class ZoneManagementView(RolePermissionRequiredMixin, TemplateView):
    required_permission = "zones.manage"
    template_name = "residents/zone_management.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        zones = list(
            Zone.objects.annotate(
                active_resident_count=Count("residents", filter=Q(residents__is_archived=False))
            ).order_by("name")
        )
        max_zone_count = max((z.active_resident_count for z in zones), default=1) or 1
        for z in zones:
            z.fill_pct = int(round((z.active_resident_count / max_zone_count) * 100))
        ctx["zones"] = zones
        ctx["total_zones_count"] = len(zones)
        ctx["total_active_residents"] = sum(z.active_resident_count for z in zones)
        ctx["zone_form"] = kwargs.get("zone_form") or ZoneForm()
        filtered_res = filter_residents_queryset(self.request.GET, archived=False).filter(
            status=Resident.Status.ACTIVE
        )
        ctx["filtered_count"] = filtered_res.count()
        ctx["residents"] = filtered_res[:100]
        ctx["filters"] = self.request.GET
        return ctx

    def post(self, request):
        form = ZoneForm(request.POST)
        if form.is_valid():
            zone = form.save(commit=False)
            zone.created_by = request.user
            zone.save()
            log_activity(
                actor=request.user,
                action_type=AuditLog.ActionType.CREATE,
                target_table="residents_zone",
                reference_id=zone.pk,
                description=f"Added zone/purok '{zone.name}'.",
                request=request,
            )
            messages.success(request, f"Zone '{zone.name}' added.")
            return redirect("residents:zone_management")
        return self.render_to_response(self.get_context_data(zone_form=form))


class ZoneUpdateView(RolePermissionRequiredMixin, UpdateView):
    required_permission = "zones.manage"
    model = Zone
    form_class = ZoneForm
    template_name = "residents/zone_edit.html"
    success_url = reverse_lazy("residents:zone_management")

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="residents_zone",
            reference_id=self.object.pk,
            description=f"Renamed zone/purok to '{self.object.name}'.",
            request=self.request,
        )
        messages.success(self.request, f"Zone updated to '{self.object.name}'.")
        return response


class ZoneDeleteView(RolePermissionRequiredMixin, View):
    required_permission = "zones.manage"

    def post(self, request, pk):
        zone = get_object_or_404(Zone, pk=pk)
        name = zone.name
        try:
            zone.delete()
            log_activity(
                actor=request.user,
                action_type=AuditLog.ActionType.DELETE,
                target_table="residents_zone",
                reference_id=pk,
                description=f"Deleted empty zone/purok '{name}'.",
                request=request,
            )
            messages.success(request, f"Zone '{name}' deleted.")
        except ProtectedError:
            messages.error(request, f"Cannot delete '{name}' because residents are still assigned to it.")
        return redirect("residents:zone_management")


class ZonePrintReportView(RolePermissionRequiredMixin, TemplateView):
    required_permissions = ("zones.manage", "reports.view")
    template_name = "residents/zone_print.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["residents"] = filter_residents_queryset(self.request.GET, archived=False).filter(
            status=Resident.Status.ACTIVE
        )
        zone_id = (self.request.GET.get("zone") or "").strip()
        ctx["selected_zone"] = Zone.objects.filter(pk=int(zone_id)).first() if zone_id.isdigit() else None
        return ctx
