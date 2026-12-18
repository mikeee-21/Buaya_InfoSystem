from django.contrib import messages
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, ListView
from apps.audit.models import AuditLog
from apps.audit.services import log_activity
from apps.core.mixins import RolePermissionRequiredMixin
from apps.feedback.forms import PublicFeedbackForm
from apps.feedback.models import Review


class PublicFeedbackCreateView(CreateView):
    model = Review
    form_class = PublicFeedbackForm
    template_name = "feedback/public_feedback.html"
    success_url = reverse_lazy("feedback:public_form")

    def get_initial(self):
        initial = super().get_initial()
        if self.request.user.is_authenticated:
            initial["guest_name"] = self.request.user.full_name
        return initial

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Thank you! Your feedback has been submitted to Barangay Buaya.")
        return response


class AdminFeedbackListView(RolePermissionRequiredMixin, ListView):
    required_permission = "feedback.manage"
    model = Review
    template_name = "feedback/admin_inbox.html"
    context_object_name = "reviews"
    paginate_by = 15

    def get_queryset(self):
        qs = Review.objects.select_related("reviewed_by")
        status = (self.request.GET.get("status") or "").strip()
        if status in {Review.Status.PENDING, Review.Status.READ}:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["selected_status"] = (self.request.GET.get("status") or "").strip()
        ctx["summary"] = Review.objects.aggregate(
            total=Count("id"),
            unread=Count("id", filter=Q(status=Review.Status.PENDING)),
            avg_rating=Avg("rating"),
        )
        return ctx


class AdminFeedbackMarkReadView(RolePermissionRequiredMixin, View):
    required_permission = "feedback.manage"

    def post(self, request, pk):
        rev = get_object_or_404(Review, pk=pk)
        if rev.status != Review.Status.READ:
            rev.status = Review.Status.READ
            rev.reviewed_by = request.user
            rev.reviewed_at = timezone.now()
            rev.save(update_fields=["status", "reviewed_by", "reviewed_at"])
            log_activity(
                actor=request.user,
                action_type=AuditLog.ActionType.UPDATE,
                target_table="feedback_review",
                reference_id=rev.pk,
                description=f"Marked feedback from '{rev.guest_name}' ({rev.rating}/5) as read.",
                request=request,
            )
            messages.success(request, "Feedback marked as read.")
        return redirect("feedback:admin_inbox")
