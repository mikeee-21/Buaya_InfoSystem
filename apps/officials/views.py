from django.contrib import messages
from django.db.models import Count, ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, ListView, TemplateView, UpdateView
from apps.audit.models import AuditLog
from apps.audit.services import log_activity
from apps.core.mixins import RolePermissionRequiredMixin
from apps.officials.forms import OfficialCreateForm, OfficialEditForm, PositionForm
from apps.officials.models import Official, Position


class PublicOfficialsDirectoryView(TemplateView):
    """Public directory displaying Barangay Officials and SK Officials with hierarchy."""

    template_name = "officials/public_directory.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        active = Official.objects.select_related("resident", "resident__zone", "position").filter(
            is_active=True, resident__is_archived=False
        )
        ctx["barangay_officials"] = active.filter(position__category=Position.Category.BARANGAY)
        ctx["sk_officials"] = active.filter(position__category=Position.Category.SK)
        return ctx


class PositionListView(RolePermissionRequiredMixin, TemplateView):
    required_permission = "officials.manage"
    template_name = "officials/position_list.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        q = (self.request.GET.get("q") or "").strip()
        qs = Position.objects.annotate(
            active_count=Count("officials", filter=Q(officials__is_active=True))
        ).order_by("category", "rank_order", "name")
        if q:
            qs = qs.filter(name__icontains=q)
        positions = list(qs)
        for pos in positions:
            pos.fill_pct = min(100, int(round((pos.active_count / max(pos.max_slots, 1)) * 100)))
        ctx["positions"] = positions
        ctx["total_slots"] = sum(p.max_slots for p in positions)
        ctx["filled_slots"] = sum(p.active_count for p in positions)
        ctx["open_slots"] = max(0, ctx["total_slots"] - ctx["filled_slots"])
        ctx["form"] = kwargs.get("form") or PositionForm()
        ctx["q"] = q
        return ctx

    def post(self, request):
        form = PositionForm(request.POST)
        if form.is_valid():
            pos = form.save(commit=False)
            pos.created_by = request.user
            pos.save()
            log_activity(
                actor=request.user,
                action_type=AuditLog.ActionType.CREATE,
                target_table="officials_position",
                reference_id=pos.pk,
                description=f"Added position '{pos.name}' (max slots: {pos.max_slots}).",
                request=request,
            )
            messages.success(request, f"Position '{pos.name}' added.")
            return redirect("officials:position_list")
        return self.render_to_response(self.get_context_data(form=form))


class PositionEditView(RolePermissionRequiredMixin, UpdateView):
    required_permission = "officials.manage"
    model = Position
    form_class = PositionForm
    template_name = "officials/position_edit.html"
    success_url = reverse_lazy("officials:position_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="officials_position",
            reference_id=self.object.pk,
            description=f"Updated position '{self.object.name}' (max slots: {self.object.max_slots}).",
            request=self.request,
        )
        messages.success(self.request, f"Position '{self.object.name}' updated.")
        return response


class PositionDeleteView(RolePermissionRequiredMixin, View):
    required_permission = "officials.manage"

    def post(self, request, pk):
        pos = get_object_or_404(Position, pk=pk)
        name = pos.name
        try:
            pos.delete()
            log_activity(
                actor=request.user,
                action_type=AuditLog.ActionType.DELETE,
                target_table="officials_position",
                reference_id=pk,
                description=f"Deleted unused position '{name}'.",
                request=request,
            )
            messages.success(request, f"Position '{name}' deleted.")
        except ProtectedError:
            messages.error(request, f"Cannot delete '{name}' because officials are linked to it.")
        return redirect("officials:position_list")


class OfficialListView(RolePermissionRequiredMixin, ListView):
    required_permission = "officials.manage"
    model = Official
    template_name = "officials/official_list.html"
    context_object_name = "officials"

    def get_queryset(self):
        qs = Official.objects.select_related("resident", "resident__zone", "position").filter(is_active=True)
        pos_id = (self.request.GET.get("position") or "").strip()
        category = (self.request.GET.get("category") or "").strip()
        if pos_id.isdigit():
            qs = qs.filter(position_id=int(pos_id))
        if category in {Position.Category.BARANGAY, Position.Category.SK}:
            qs = qs.filter(position__category=category)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["positions"] = Position.objects.all()
        ctx["selected_position"] = self.request.GET.get("position", "")
        ctx["selected_category"] = self.request.GET.get("category", "")
        active_all = Official.objects.select_related("position").filter(is_active=True)
        ctx["council_stats"] = {
            "total": active_all.count(),
            "barangay": active_all.filter(position__category=Position.Category.BARANGAY).count(),
            "sk": active_all.filter(position__category=Position.Category.SK).count(),
            "endterm": Official.objects.filter(is_active=False).count(),
        }
        return ctx


class OfficialCreateView(RolePermissionRequiredMixin, CreateView):
    required_permission = "officials.manage"
    model = Official
    form_class = OfficialCreateForm
    template_name = "officials/official_form.html"
    success_url = reverse_lazy("officials:list")

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.CREATE,
            target_table="officials_official",
            reference_id=self.object.pk,
            description=f"Appointed {self.object.resident.full_name} as {self.object.position.name}.",
            request=self.request,
        )
        messages.success(
            self.request, f"{self.object.resident.full_name} appointed as {self.object.position.name}."
        )
        return response


class OfficialUpdateView(RolePermissionRequiredMixin, UpdateView):
    required_permission = "officials.manage"
    model = Official
    form_class = OfficialEditForm
    template_name = "officials/official_form.html"
    success_url = reverse_lazy("officials:list")

    def get_queryset(self):
        return Official.objects.select_related("resident", "position").filter(is_active=True)

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="officials_official",
            reference_id=self.object.pk,
            description=f"Updated official term for {self.object.resident.full_name} ({self.object.position.name}).",
            request=self.request,
        )
        messages.success(self.request, f"Official record for {self.object.resident.full_name} updated.")
        return response


class OfficialEndTermView(RolePermissionRequiredMixin, View):
    """Marks an active official as End-Term (frees the position slot immediately)."""

    required_permission = "officials.manage"

    def post(self, request, pk):
        official = get_object_or_404(Official.objects.select_related("resident", "position"), pk=pk, is_active=True)
        official.is_active = False
        official.ended_at = timezone.now()
        official.save(update_fields=["is_active", "ended_at", "updated_at"])
        log_activity(
            actor=request.user,
            action_type=AuditLog.ActionType.ARCHIVE,
            target_table="officials_official",
            reference_id=official.pk,
            description=f"Marked {official.resident.full_name} ({official.position.name}) as End-Term.",
            request=request,
        )
        messages.success(
            request,
            f"{official.resident.full_name} moved to End-Term history. The {official.position.name} slot is now open.",
        )
        return redirect("officials:list")


class EndTermOfficialListView(RolePermissionRequiredMixin, ListView):
    required_permission = "officials.manage"
    model = Official
    template_name = "officials/endterm_list.html"
    context_object_name = "officials"
    paginate_by = 20

    def get_queryset(self):
        qs = Official.objects.select_related("resident", "position").filter(is_active=False).order_by("-ended_at")
        pos_id = (self.request.GET.get("position") or "").strip()
        if pos_id.isdigit():
            qs = qs.filter(position_id=int(pos_id))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["positions"] = Position.objects.all()
        ctx["selected_position"] = self.request.GET.get("position", "")
        return ctx
