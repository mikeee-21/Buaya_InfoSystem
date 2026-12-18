from datetime import date
from django.contrib import messages
from django.urls import reverse_lazy
from django.views.generic import TemplateView, UpdateView
from apps.announcements.models import Announcement
from apps.audit.services import log_activity
from apps.core.forms import BarangayProfileForm
from apps.core.mixins import AdminRequiredMixin, SuperAdminRequiredMixin
from apps.core.models import BarangayProfile
from apps.events.models import CalendarEvent
from apps.officials.models import Official, Position


class PublicHomeView(TemplateView):
    template_name = "core/home.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["latest_announcements"] = (
            Announcement.objects.select_related("announcement_type", "author").prefetch_related("images")[:3]
        )
        ctx["featured_officials"] = Official.objects.select_related("resident", "position").filter(
            is_active=True, resident__is_archived=False, position__category=Position.Category.BARANGAY
        )[:4]
        ctx["upcoming_events"] = CalendarEvent.objects.filter(event_date__gte=date.today())[:4]
        return ctx


class PublicBarangayProfileView(TemplateView):
    template_name = "core/barangay_profile_public.html"


class AdminBarangayProfileView(AdminRequiredMixin, TemplateView):
    template_name = "core/barangay_profile_admin.html"


class SuperAdminBarangayProfileEditView(SuperAdminRequiredMixin, UpdateView):
    model = BarangayProfile
    form_class = BarangayProfileForm
    template_name = "core/barangay_profile_edit.html"
    success_url = reverse_lazy("core:superadmin_barangay_profile_edit")

    def get_object(self, queryset=None):
        return BarangayProfile.get_solo()

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type="UPDATE",
            target_table="barangay_profile",
            reference_id=self.object.pk,
            description=f"Updated Barangay Profile ({self.object.name})",
            request=self.request,
        )
        messages.success(self.request, "Barangay profile updated successfully.")
        return response
