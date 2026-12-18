from django.db.models import Q
from django.views.generic import ListView
from apps.audit.models import AuditLog
from apps.core.mixins import RolePermissionRequiredMixin, SuperAdminRequiredMixin


class BaseAuditLogListView(ListView):
    model = AuditLog
    context_object_name = "logs"
    paginate_by = 25

    def get_queryset(self):
        qs = AuditLog.objects.select_related("actor", "actor__role")
        q = self.request.GET.get("q", "").strip()
        action = self.request.GET.get("action", "").strip()
        if q:
            qs = qs.filter(
                Q(description__icontains=q)
                | Q(target_table__icontains=q)
                | Q(actor__username__icontains=q)
                | Q(actor__first_name__icontains=q)
                | Q(actor__last_name__icontains=q)
            )
        if action:
            qs = qs.filter(action_type=action)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["action_choices"] = AuditLog.ActionType.choices
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["selected_action"] = self.request.GET.get("action", "").strip()
        return ctx


class AdminAuditLogListView(RolePermissionRequiredMixin, BaseAuditLogListView):
    required_permission = "audit.view"
    template_name = "audit/audit_log_list.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["page_scope"] = "admin"
        return ctx


class SuperAdminAuditLogListView(SuperAdminRequiredMixin, BaseAuditLogListView):
    template_name = "audit/audit_log_list.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["page_scope"] = "superadmin"
        return ctx
