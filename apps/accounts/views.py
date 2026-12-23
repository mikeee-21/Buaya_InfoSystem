from collections import defaultdict
from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, ListView, TemplateView, UpdateView
from apps.accounts.forms import (
    AdminCreateForm,
    AdminEditForm,
    LoginForm,
    ResidentRegistrationForm,
    RoleForm,
    SelfProfileForm,
)
from apps.accounts.models import LoginSession, PermissionCode, Role, User
from apps.audit.models import AuditLog
from apps.audit.services import get_client_ip, log_activity
from apps.core.mixins import AdminRequiredMixin, ResidentRequiredMixin, SuperAdminRequiredMixin


class StaffLoginView(View):
    template_name = "accounts/login.html"

    def get(self, request):
        if request.user.is_authenticated:
            return redirect("accounts:post_login_redirect")
        return render(request, self.template_name, {"form": LoginForm()})

    def post(self, request):
        form = LoginForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form})

        username = form.cleaned_data["username"].strip()
        password = form.cleaned_data["password"]

        # Look up user first ONLY to enforce lockout before password check (never expose existence!)
        candidate = User.objects.select_related("role").filter(username=username).first()
        if candidate and candidate.is_locked_out:
            messages.error(
                request,
                "This account is temporarily locked due to repeated failed login attempts. "
                "Please wait a few minutes or contact the Super Admin.",
            )
            return render(request, self.template_name, {"form": form}, status=429)

        user = authenticate(request, username=username, password=password)
        if user is None:
            if candidate and candidate.is_active:
                candidate.record_failed_login()
            # Generic error prevents username enumeration
            messages.error(request, "Invalid username or password.")
            return render(request, self.template_name, {"form": form}, status=401)

        user.reset_login_attempts()
        auth_login(request, user)  # Rotates session key automatically (prevents session fixation)

        session_rec = LoginSession.objects.create(
            user=user,
            session_key=request.session.session_key or "",
            ip_address=get_client_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:255],
            is_active=True,
        )
        request.session["login_session_id"] = session_rec.pk

        log_activity(
            actor=user,
            action_type=AuditLog.ActionType.LOGIN,
            target_table="accounts_user",
            reference_id=user.pk,
            description=f"{user.full_name} ({user.username}) logged in.",
            request=request,
        )

        next_url = request.POST.get("next") or request.GET.get("next")
        if next_url and next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)
        return redirect("accounts:post_login_redirect")


class PostLoginRedirectView(LoginRequiredMixin, View):
    def get(self, request):
        if request.user.is_super_admin:
            return redirect("accounts:superadmin_dashboard")
        if request.user.is_staff_account:
            return redirect("accounts:admin_dashboard")
        return redirect("accounts:resident_portal")


class ResidentRegisterView(View):
    """Optional resident self-registration with automatic server-side resident registry linking."""

    template_name = "accounts/resident_register.html"

    def get(self, request):
        if request.user.is_authenticated:
            return redirect("accounts:post_login_redirect")
        return render(request, self.template_name, {"form": ResidentRegistrationForm()})

    def post(self, request):
        if request.user.is_authenticated:
            return redirect("accounts:post_login_redirect")
        form = ResidentRegistrationForm(request.POST)
        if form.is_valid():
            from apps.documents.services import match_resident_server_side

            user = form.save(commit=False)
            matched = match_resident_server_side(
                first_name=user.first_name,
                last_name=user.last_name,
                date_of_birth=form.cleaned_data["date_of_birth"],
            )
            if matched and not hasattr(matched, "portal_account"):
                user.resident_profile = matched
            user.save()

            auth_login(request, user)
            log_activity(
                actor=user,
                action_type=AuditLog.ActionType.CREATE,
                target_table="accounts_user",
                reference_id=user.pk,
                description=f"Resident portal account '{user.username}' registered (linked resident: {user.resident_profile_id or 'none'}).",
                request=request,
            )
            messages.success(request, f"Welcome, {user.full_name}! Your Resident Portal account is ready.")
            return redirect("accounts:resident_portal")
        return render(request, self.template_name, {"form": form})


class ResidentPortalView(ResidentRequiredMixin, TemplateView):
    """Citizen dashboard showing linked resident profile & personal document request history."""

    template_name = "accounts/resident_portal.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_staff_account:
            return redirect("accounts:post_login_redirect")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        from apps.blotter.models import IncidentReport
        from apps.documents.models import DocumentRequest

        ctx = super().get_context_data(**kwargs)
        resident = self.request.user.resident_profile
        ctx["resident_profile"] = resident
        cond = Q(submitted_by=self.request.user)
        if resident is not None:
            cond |= Q(resident=resident)
        ctx["my_requests"] = (
            DocumentRequest.objects.select_related("certificate_type").filter(cond).distinct().order_by("-created_at")
        )
        inc_cond = Q(submitted_by=self.request.user)
        if resident is not None:
            inc_cond |= Q(reporter_resident=resident)
        ctx["my_incidents"] = (
            IncidentReport.objects.select_related("incident_type", "severity", "blotter_case")
            .filter(inc_cond)
            .distinct()
            .order_by("-created_at")
        )
        return ctx


class StaffLogoutView(View):
    """POST-only logout with CSRF protection that closes only the current LoginSession."""

    def post(self, request):
        if request.user.is_authenticated:
            session_id = request.session.get("login_session_id")
            if session_id:
                LoginSession.objects.filter(pk=session_id, user=request.user, is_active=True).update(
                    is_active=False,
                    logout_time=timezone.now(),
                )
            elif request.session.session_key:
                LoginSession.objects.filter(
                    session_key=request.session.session_key, user=request.user, is_active=True
                ).update(is_active=False, logout_time=timezone.now())

            log_activity(
                actor=request.user,
                action_type=AuditLog.ActionType.LOGOUT,
                target_table="accounts_user",
                reference_id=request.user.pk,
                description=f"{request.user.full_name} ({request.user.username}) logged out.",
                request=request,
            )
            auth_logout(request)
            messages.success(request, "You have been signed out safely.")
        return redirect("core:home")

    def get(self, request):
        return HttpResponseForbidden("Logout must be submitted via POST.")


class AdminDashboardPlaceholderView(AdminRequiredMixin, TemplateView):
    """Live Barangay Operations Dashboard with real-time KPIs, zone chart, pending requests & officials."""

    template_name = "accounts/admin_dashboard.html"

    def get_context_data(self, **kwargs):
        import json
        from apps.documents.models import DocumentRequest
        from apps.feedback.models import Review
        from apps.officials.models import Official
        from apps.reports.services import get_dashboard_kpis, get_zone_population_stats

        ctx = super().get_context_data(**kwargs)
        ctx["kpis"] = get_dashboard_kpis()
        ctx["unread_feedback_count"] = Review.objects.filter(status=Review.Status.PENDING).count()
        ctx["pending_requests_feed"] = DocumentRequest.objects.select_related("certificate_type").filter(
            status=DocumentRequest.Status.PENDING
        )[:5]
        ctx["active_officials"] = Official.objects.select_related("resident", "position").filter(
            is_active=True, resident__is_archived=False
        )[:6]
        ctx["zone_chart_json"] = json.dumps(get_zone_population_stats())
        ctx["active_admins"] = (
            User.objects.filter(is_active=True, login_sessions__is_active=True)
            .select_related("role")
            .distinct()[:8]
        )
        ctx["recent_logs"] = AuditLog.objects.select_related("actor")[:6]
        return ctx


class SelfProfileView(AdminRequiredMixin, View):
    template_name = "accounts/profile.html"

    def get(self, request):
        return render(
            request,
            self.template_name,
            {
                "profile_form": SelfProfileForm(instance=request.user),
                "password_form": PasswordChangeForm(request.user),
            },
        )

    def post(self, request):
        action = request.POST.get("form_action", "profile")
        if action == "password":
            password_form = PasswordChangeForm(request.user, request.POST)
            profile_form = SelfProfileForm(instance=request.user)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                log_activity(
                    actor=request.user,
                    action_type=AuditLog.ActionType.UPDATE,
                    target_table="accounts_user",
                    reference_id=request.user.pk,
                    description="Updated own account password.",
                    request=request,
                )
                messages.success(request, "Password changed successfully.")
                return redirect("accounts:profile")
        else:
            profile_form = SelfProfileForm(request.POST, request.FILES, instance=request.user)
            password_form = PasswordChangeForm(request.user)
            if profile_form.is_valid():
                profile_form.save()
                log_activity(
                    actor=request.user,
                    action_type=AuditLog.ActionType.UPDATE,
                    target_table="accounts_user",
                    reference_id=request.user.pk,
                    description="Updated own admin profile.",
                    request=request,
                )
                messages.success(request, "Profile updated successfully.")
                return redirect("accounts:profile")
        return render(
            request,
            self.template_name,
            {"profile_form": profile_form, "password_form": password_form},
        )


# ==================== SUPER ADMIN CONSOLE ====================


class SuperAdminDashboardView(SuperAdminRequiredMixin, TemplateView):
    template_name = "accounts/superadmin_dashboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        staff_qs = User.objects.select_related("role").filter(Q(is_staff=True) | Q(is_superuser=True))
        ctx["total_admins"] = staff_qs.count()
        ctx["active_admin_accounts"] = staff_qs.filter(is_active=True).count()
        ctx["inactive_admin_accounts"] = staff_qs.filter(is_active=False).count()
        ctx["locked_accounts"] = staff_qs.filter(locked_until__gt=timezone.now()).count()
        ctx["online_admins"] = (
            staff_qs.filter(is_active=True, login_sessions__is_active=True).distinct()
        )
        ctx["recent_sessions"] = LoginSession.objects.select_related("user", "user__role").filter(
            Q(user__is_staff=True) | Q(user__is_superuser=True)
        )[:15]
        ctx["recent_logs"] = AuditLog.objects.select_related("actor")[:12]
        ctx["roles_count"] = Role.objects.count()
        return ctx


class SuperAdminUserListView(SuperAdminRequiredMixin, ListView):
    model = User
    template_name = "accounts/admin_list.html"
    context_object_name = "admins"
    paginate_by = 15

    def get_queryset(self):
        qs = (
            User.objects.select_related("role")
            .prefetch_related("role__permissions")
            .filter(Q(is_staff=True) | Q(is_superuser=True))
        )
        q = self.request.GET.get("q", "").strip()
        role_id = self.request.GET.get("role", "").strip()
        status = self.request.GET.get("status", "").strip()

        if q:
            qs = qs.filter(
                Q(username__icontains=q)
                | Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
                | Q(email__icontains=q)
            )
        if role_id.isdigit():
            qs = qs.filter(role_id=int(role_id))
        if status == "active":
            qs = qs.filter(is_active=True)
        elif status == "inactive":
            qs = qs.filter(is_active=False)
        elif status == "locked":
            qs = qs.filter(locked_until__gt=timezone.now())
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["roles"] = Role.objects.all()
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["selected_role"] = self.request.GET.get("role", "").strip()
        ctx["selected_status"] = self.request.GET.get("status", "").strip()
        return ctx


class SuperAdminUserCreateView(SuperAdminRequiredMixin, CreateView):
    model = User
    form_class = AdminCreateForm
    template_name = "accounts/admin_form.html"
    success_url = reverse_lazy("accounts:admin_list")

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.CREATE,
            target_table="accounts_user",
            reference_id=self.object.pk,
            description=f"Created admin account '{self.object.username}' with role '{self.object.role}'.",
            request=self.request,
        )
        messages.success(self.request, f"Admin account '{self.object.username}' created successfully.")
        return response


class SuperAdminUserEditView(SuperAdminRequiredMixin, UpdateView):
    model = User
    form_class = AdminEditForm
    template_name = "accounts/admin_form.html"
    success_url = reverse_lazy("accounts:admin_list")

    def get_queryset(self):
        return User.objects.filter(is_superuser=False).exclude(role__is_superadmin=True)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["actor"] = self.request.user
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="accounts_user",
            reference_id=self.object.pk,
            description=f"Updated admin account '{self.object.username}' (role: '{self.object.role}').",
            request=self.request,
        )
        messages.success(self.request, f"Admin account '{self.object.username}' updated successfully.")
        return response


class SuperAdminToggleUserStatusView(SuperAdminRequiredMixin, View):
    def post(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        if target.pk == request.user.pk or target.is_super_admin:
            messages.error(request, "You cannot deactivate your own or a Super Admin account.")
            return redirect("accounts:admin_list")

        target.is_active = not target.is_active
        target.save(update_fields=["is_active"])
        if not target.is_active:
            LoginSession.objects.filter(user=target, is_active=True).update(
                is_active=False, logout_time=timezone.now()
            )
            action_label = "Deactivated"
        else:
            action_label = "Reactivated"

        log_activity(
            actor=request.user,
            action_type=AuditLog.ActionType.STATUS,
            target_table="accounts_user",
            reference_id=target.pk,
            description=f"{action_label} admin account '{target.username}'.",
            request=request,
        )
        messages.success(request, f"{action_label} account '{target.username}'.")
        return redirect("accounts:admin_list")


class SuperAdminUnlockUserView(SuperAdminRequiredMixin, View):
    def post(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        target.reset_login_attempts()
        log_activity(
            actor=request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="accounts_user",
            reference_id=target.pk,
            description=f"Unlocked admin account '{target.username}'.",
            request=request,
        )
        messages.success(request, f"Unlocked account '{target.username}'.")
        return redirect("accounts:admin_list")


class SuperAdminRoleListView(SuperAdminRequiredMixin, ListView):
    model = Role
    template_name = "accounts/role_list.html"
    context_object_name = "roles"

    def get_queryset(self):
        return Role.objects.prefetch_related("permissions", "users")


def _grouped_permissions():
    grouped = defaultdict(list)
    for perm in PermissionCode.objects.all():
        grouped[perm.group].append(perm)
    return dict(grouped)


class SuperAdminRoleCreateView(SuperAdminRequiredMixin, CreateView):
    model = Role
    form_class = RoleForm
    template_name = "accounts/role_form.html"
    success_url = reverse_lazy("accounts:role_list")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["grouped_permissions"] = _grouped_permissions()
        return ctx

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.CREATE,
            target_table="accounts_role",
            reference_id=self.object.pk,
            description=f"Created role '{self.object.name}'.",
            request=self.request,
        )
        messages.success(self.request, f"Role '{self.object.name}' created.")
        return response


class SuperAdminRoleEditView(SuperAdminRequiredMixin, UpdateView):
    model = Role
    form_class = RoleForm
    template_name = "accounts/role_form.html"
    success_url = reverse_lazy("accounts:role_list")

    def get_queryset(self):
        return Role.objects.filter(is_superadmin=False)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["grouped_permissions"] = _grouped_permissions()
        ctx["selected_perm_ids"] = set(self.object.permissions.values_list("pk", flat=True))
        return ctx

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="accounts_role",
            reference_id=self.object.pk,
            description=f"Updated permissions for role '{self.object.name}'.",
            request=self.request,
        )
        messages.success(self.request, f"Role '{self.object.name}' updated.")
        return response
