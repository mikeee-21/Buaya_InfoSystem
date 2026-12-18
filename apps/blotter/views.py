from django.contrib import messages
from django.db.models import Count, Q
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView, UpdateView
from apps.audit.models import AuditLog
from apps.audit.services import log_activity
from apps.blotter.forms import BlotterCaseForm
from apps.blotter.models import BlotterCase
from apps.core.mixins import RolePermissionRequiredMixin


class BlotterListView(RolePermissionRequiredMixin, ListView):
    required_permission = "blotter.manage"
    model = BlotterCase
    template_name = "blotter/blotter_list.html"
    context_object_name = "cases"
    paginate_by = 15

    def get_queryset(self):
        qs = BlotterCase.objects.select_related("complainant_resident", "respondent_resident", "recorded_by")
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
        return BlotterCase.objects.select_related("complainant_resident", "respondent_resident", "recorded_by")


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
