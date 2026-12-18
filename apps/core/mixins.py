"""Role-Based Access Control (RBAC) mixins enforced server-side on all protected views."""
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied


class AdminRequiredMixin(LoginRequiredMixin):
    """Requires an authenticated, active staff/admin or superadmin account (blocks resident accounts)."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not request.user.is_active or not request.user.is_staff_account:
            raise PermissionDenied("Staff privileges are required to access this portal.")
        return super().dispatch(request, *args, **kwargs)


class ResidentRequiredMixin(LoginRequiredMixin):
    """Requires an authenticated resident portal account."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not request.user.is_active:
            raise PermissionDenied("Your account is deactivated.")
        return super().dispatch(request, *args, **kwargs)


class SuperAdminRequiredMixin(AdminRequiredMixin):
    """Restricts access strictly to Super Admin accounts."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not request.user.is_super_admin:
            raise PermissionDenied("Super Admin privileges are required to access this page.")
        return super().dispatch(request, *args, **kwargs)


class RolePermissionRequiredMixin(AdminRequiredMixin):
    """Enforces one or more granular permission codes on the logged-in user's role."""

    required_permission: str | None = None
    required_permissions: tuple[str, ...] = ()

    def get_required_permissions(self) -> tuple[str, ...]:
        if self.required_permission:
            return (self.required_permission,)
        return self.required_permissions

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        codes = self.get_required_permissions()
        if codes and not any(request.user.has_perm_code(code) for code in codes):
            raise PermissionDenied("You do not have permission to access this resource.")
        return super().dispatch(request, *args, **kwargs)
