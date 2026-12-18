from datetime import date
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView, UpdateView
from apps.audit.models import AuditLog
from apps.audit.services import log_activity
from apps.core.mixins import RolePermissionRequiredMixin
from apps.documents.forms import CertificateTypeForm, PublicDocumentRequestForm, RequestReviewForm
from apps.documents.models import CertificateType, DocumentRequest
from apps.documents.services import (
    build_requests_csv_response,
    generate_qr_data_uri,
    match_resident_server_side,
    send_request_notification,
)
from apps.officials.services import get_active_signatories


# ==================== PUBLIC CITIZEN VIEWS ====================


class PublicDocumentRequestCreateView(View):
    template_name = "documents/public_request_form.html"

    def _initial_for_user(self, user):
        if not user.is_authenticated:
            return {}
        res = getattr(user, "resident_profile", None)
        if res:
            return {
                "first_name": res.first_name,
                "middle_name": res.middle_name,
                "last_name": res.last_name,
                "suffix": res.suffix,
                "date_of_birth": res.date_of_birth,
                "place_of_birth": res.place_of_birth,
                "civil_status": res.civil_status,
                "contact_number": res.contact_number or user.contact_number,
                "email": res.email or user.email,
            }
        return {
            "first_name": user.first_name,
            "middle_name": user.middle_name,
            "last_name": user.last_name,
            "suffix": user.suffix,
            "contact_number": user.contact_number,
            "email": user.email,
        }

    def get(self, request):
        form = PublicDocumentRequestForm(initial=self._initial_for_user(request.user))
        cert_types = CertificateType.objects.filter(is_active=True)
        return render(request, self.template_name, {"form": form, "cert_types": cert_types})

    def post(self, request):
        form = PublicDocumentRequestForm(request.POST)
        cert_types = CertificateType.objects.filter(is_active=True)
        if form.is_valid():
            doc_req = form.save(commit=False)
            if request.user.is_authenticated:
                doc_req.submitted_by = request.user
            # Server-side resident matching (never trusting client res_id)
            linked_res = getattr(request.user, "resident_profile", None) if request.user.is_authenticated else None
            doc_req.resident = linked_res or match_resident_server_side(
                first_name=doc_req.first_name,
                last_name=doc_req.last_name,
                date_of_birth=doc_req.date_of_birth,
            )
            doc_req.save()
            send_request_notification(doc_req, "submitted")
            return redirect("documents:public_request_receipt", tracking_code=doc_req.tracking_code)
        return render(request, self.template_name, {"form": form, "cert_types": cert_types})


class PublicRequestReceiptView(TemplateView):
    template_name = "documents/public_request_receipt.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["doc_request"] = get_object_or_404(
            DocumentRequest.objects.select_related("certificate_type"),
            tracking_code=self.kwargs["tracking_code"],
        )
        return ctx


class PublicRequestTrackView(TemplateView):
    """Public tracking code lookup showing status without leaking sensitive PII."""

    template_name = "documents/public_track.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        code = (self.request.GET.get("code") or "").strip().upper()
        ctx["code"] = code
        ctx["searched"] = bool(code)
        if code:
            ctx["doc_request"] = (
                DocumentRequest.objects.select_related("certificate_type")
                .filter(tracking_code__iexact=code)
                .first()
            )
        return ctx


class PublicCertificateVerifyView(TemplateView):
    """QR Code verification page confirming authenticity & validity of a printed certificate."""

    template_name = "documents/public_verify.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["doc_request"] = get_object_or_404(
            DocumentRequest.objects.select_related("certificate_type"),
            verification_token=self.kwargs["token"],
        )
        return ctx


# ==================== ADMIN DOCUMENT WORKFLOW ====================


class DocumentManagementHubView(RolePermissionRequiredMixin, TemplateView):
    required_permission = "documents.manage"
    template_name = "documents/admin_hub.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["cert_types"] = (
            CertificateType.objects.filter(is_active=True)
            .annotate(request_count=Count("requests"))
            .order_by("name")
        )
        cert_form = kwargs.get("cert_form") or CertificateTypeForm()
        ctx["cert_form"] = cert_form
        ctx["show_add_cert_form"] = bool(cert_form.errors)

        qs = DocumentRequest.objects.select_related(
            "certificate_type", "resident", "resident__zone", "processed_by"
        )
        q = (self.request.GET.get("q") or "").strip()
        status_filter = (self.request.GET.get("status") or "").strip()
        if q:
            qs = qs.filter(
                Q(tracking_code__icontains=q)
                | Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
                | Q(purpose__icontains=q)
                | Q(certificate_type__name__icontains=q)
            )
        if status_filter in {s[0] for s in DocumentRequest.Status.choices}:
            qs = qs.filter(status=status_filter)

        ctx["requests"] = qs[:50]
        ctx["counts"] = DocumentRequest.objects.aggregate(
            total=Count("id"),
            pending=Count("id", filter=Q(status=DocumentRequest.Status.PENDING)),
            approved=Count("id", filter=Q(status=DocumentRequest.Status.APPROVED)),
            rejected=Count("id", filter=Q(status=DocumentRequest.Status.REJECTED)),
            claimed=Count("id", filter=Q(claim_status=DocumentRequest.ClaimStatus.CLAIMED)),
        )
        ctx["q"] = q
        ctx["selected_status"] = status_filter
        return ctx

    def post(self, request):
        name_raw = (request.POST.get("name") or "").strip()
        # Reactivate soft-deleted certificate type if an exact name matches
        soft_deleted = CertificateType.objects.filter(name__iexact=name_raw, is_active=False).first()
        if soft_deleted:
            soft_deleted.is_active = True
            soft_deleted.save(update_fields=["is_active"])
            log_activity(
                actor=request.user,
                action_type=AuditLog.ActionType.RESTORE,
                target_table="documents_certificatetype",
                reference_id=soft_deleted.pk,
                description=f"Reactivated certificate type '{soft_deleted.name}'.",
                request=request,
            )
            messages.success(request, f"Previously deleted certificate type '{soft_deleted.name}' was reactivated.")
            return redirect("documents:admin_hub")

        form = CertificateTypeForm(request.POST)
        if form.is_valid():
            cert = form.save(commit=False)
            cert.created_by = request.user
            cert.save()
            log_activity(
                actor=request.user,
                action_type=AuditLog.ActionType.CREATE,
                target_table="documents_certificatetype",
                reference_id=cert.pk,
                description=f"Added certificate type '{cert.name}'.",
                request=request,
            )
            messages.success(request, f"Certificate type '{cert.name}' added.")
            return redirect("documents:admin_hub")
        return self.render_to_response(self.get_context_data(cert_form=form))


class CertificateTypeUpdateView(RolePermissionRequiredMixin, UpdateView):
    required_permission = "documents.manage"
    model = CertificateType
    form_class = CertificateTypeForm
    template_name = "documents/certificate_type_edit.html"
    success_url = reverse_lazy("documents:admin_hub")

    def get_queryset(self):
        return CertificateType.objects.filter(is_active=True)

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="documents_certificatetype",
            reference_id=self.object.pk,
            description=f"Updated certificate type '{self.object.name}'.",
            request=self.request,
        )
        messages.success(self.request, f"Certificate type '{self.object.name}' updated.")
        return response


class CertificateTypeDeleteView(RolePermissionRequiredMixin, View):
    """Soft-deletes a certificate type so historical document requests remain intact."""

    required_permission = "documents.manage"

    def post(self, request, pk):
        cert = get_object_or_404(CertificateType, pk=pk, is_active=True)
        cert.is_active = False
        cert.save(update_fields=["is_active"])
        log_activity(
            actor=request.user,
            action_type=AuditLog.ActionType.ARCHIVE,
            target_table="documents_certificatetype",
            reference_id=cert.pk,
            description=f"Archived certificate type '{cert.name}'.",
            request=request,
        )
        messages.success(request, f"Certificate type '{cert.name}' archived.")
        return redirect("documents:admin_hub")


class PendingRequestListView(RolePermissionRequiredMixin, ListView):
    required_permission = "documents.manage"
    model = DocumentRequest
    template_name = "documents/pending_list.html"
    context_object_name = "requests"
    paginate_by = 15

    def get_queryset(self):
        return (
            DocumentRequest.objects.select_related(
                "certificate_type", "resident", "resident__zone", "resident__household"
            )
            .filter(status=DocumentRequest.Status.PENDING)
            .order_by("-created_at")
        )

    def get_context_data(self, **kwargs):
        from apps.blotter.services import get_open_blotter_cases_for_applicant

        ctx = super().get_context_data(**kwargs)
        page_requests = list(ctx["requests"])
        flagged_count = 0
        indigent_count = 0
        for req in page_requests:
            open_cases = get_open_blotter_cases_for_applicant(
                resident=req.resident,
                first_name=req.first_name,
                last_name=req.last_name,
            )
            req.open_blotter_count = len(open_cases)
            req.is_indigent_hh = bool(
                req.resident_id
                and req.resident.household_id
                and req.resident.household.income_bracket == "indigent"
            )
            if req.open_blotter_count:
                flagged_count += 1
            if req.is_indigent_hh:
                indigent_count += 1

        ctx["requests"] = page_requests
        all_pending = DocumentRequest.objects.filter(status=DocumentRequest.Status.PENDING)
        ctx["pending_stats"] = {
            "total": all_pending.count(),
            "verified": all_pending.filter(resident__isnull=False).count(),
            "unmatched": all_pending.filter(resident__isnull=True).count(),
            "flagged_blotter": flagged_count,
            "indigent": indigent_count,
        }
        return ctx


class RequestReviewView(RolePermissionRequiredMixin, View):
    required_permission = "documents.manage"
    template_name = "documents/request_review.html"

    def _review_context(self, doc_req, form):
        from apps.blotter.services import get_open_blotter_cases_for_applicant

        open_blotters = get_open_blotter_cases_for_applicant(
            resident=doc_req.resident,
            first_name=doc_req.first_name,
            last_name=doc_req.last_name,
        )
        return {"doc_request": doc_req, "form": form, "open_blotters": open_blotters}

    def get(self, request, pk):
        doc_req = get_object_or_404(
            DocumentRequest.objects.select_related(
                "certificate_type", "resident", "resident__zone", "resident__household"
            ),
            pk=pk,
        )
        form = RequestReviewForm(instance=doc_req)
        return render(request, self.template_name, self._review_context(doc_req, form))

    def post(self, request, pk):
        doc_req = get_object_or_404(
            DocumentRequest.objects.select_related(
                "certificate_type", "resident", "resident__zone", "resident__household"
            ),
            pk=pk,
        )
        form = RequestReviewForm(request.POST, instance=doc_req)
        if form.is_valid():
            decision = form.cleaned_data["decision"]
            doc_req = form.save(commit=False)
            doc_req.status = decision
            doc_req.processed_by = request.user
            if decision == DocumentRequest.Status.APPROVED:
                doc_req.approved_at = timezone.now()
                action_type = AuditLog.ActionType.APPROVE
            else:
                doc_req.approved_at = None
                action_type = AuditLog.ActionType.REJECT
            doc_req.save()

            log_activity(
                actor=request.user,
                action_type=action_type,
                target_table="documents_documentrequest",
                reference_id=doc_req.pk,
                description=f"{decision.capitalize()} {doc_req.certificate_type.name} request {doc_req.tracking_code} for {doc_req.full_name}.",
                request=request,
            )
            send_request_notification(doc_req, decision)
            messages.success(request, f"Request {doc_req.tracking_code} marked as {doc_req.get_status_display()}.")
            if decision == DocumentRequest.Status.APPROVED:
                return redirect("documents:approved_list")
            return redirect("documents:pending_list")
        return render(request, self.template_name, self._review_context(doc_req, form))


class ApprovedRequestListView(RolePermissionRequiredMixin, ListView):
    required_permission = "documents.manage"
    model = DocumentRequest
    template_name = "documents/approved_list.html"
    context_object_name = "requests"
    paginate_by = 15

    def get_queryset(self):
        return DocumentRequest.objects.select_related("certificate_type", "resident", "processed_by").filter(
            status=DocumentRequest.Status.APPROVED
        )


class ClaimedTrackerListView(RolePermissionRequiredMixin, ListView):
    """Accurately categorizes Claimed, Approved-Unclaimed, and Rejected requests."""

    required_permission = "documents.manage"
    model = DocumentRequest
    template_name = "documents/claimed_tracker.html"
    context_object_name = "requests"
    paginate_by = 15

    def get_queryset(self):
        qs = DocumentRequest.objects.select_related("certificate_type", "processed_by").exclude(
            status=DocumentRequest.Status.PENDING
        )
        tab = (self.request.GET.get("tab") or "all").strip()
        if tab == "claimed":
            qs = qs.filter(status=DocumentRequest.Status.APPROVED, claim_status=DocumentRequest.ClaimStatus.CLAIMED)
        elif tab == "unclaimed":
            qs = qs.filter(
                status=DocumentRequest.Status.APPROVED, claim_status=DocumentRequest.ClaimStatus.NOT_CLAIMED
            )
        elif tab == "rejected":
            qs = qs.filter(status=DocumentRequest.Status.REJECTED)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["active_tab"] = (self.request.GET.get("tab") or "all").strip()
        ctx["tab_counts"] = DocumentRequest.objects.aggregate(
            claimed=Count(
                "id",
                filter=Q(status=DocumentRequest.Status.APPROVED, claim_status=DocumentRequest.ClaimStatus.CLAIMED),
            ),
            unclaimed=Count(
                "id",
                filter=Q(
                    status=DocumentRequest.Status.APPROVED, claim_status=DocumentRequest.ClaimStatus.NOT_CLAIMED
                ),
            ),
            rejected=Count("id", filter=Q(status=DocumentRequest.Status.REJECTED)),
        )
        return ctx


class MarkRequestClaimedView(RolePermissionRequiredMixin, View):
    required_permission = "documents.manage"

    def post(self, request, pk):
        from decimal import Decimal, InvalidOperation

        doc_req = get_object_or_404(DocumentRequest.objects.select_related("certificate_type"), pk=pk)
        if doc_req.status != DocumentRequest.Status.APPROVED:
            messages.error(request, "Only approved requests can be marked as claimed.")
            return redirect("documents:approved_list")

        or_number = (request.POST.get("or_number") or "").strip()[:40]
        raw_amount = (request.POST.get("amount_paid") or "").strip()
        try:
            amount_paid = Decimal(raw_amount) if raw_amount != "" else doc_req.certificate_type.fee
            if amount_paid < 0:
                amount_paid = doc_req.certificate_type.fee
        except InvalidOperation:
            amount_paid = doc_req.certificate_type.fee

        doc_req.claim_status = DocumentRequest.ClaimStatus.CLAIMED
        doc_req.claimed_at = timezone.now()
        doc_req.or_number = or_number
        doc_req.amount_paid = amount_paid
        if not doc_req.date_issued:
            doc_req.date_issued = date.today()
        doc_req.save(update_fields=["claim_status", "claimed_at", "or_number", "amount_paid", "date_issued", "updated_at"])

        or_note = f" (OR #{or_number}, ₱{amount_paid})" if or_number else f" (₱{amount_paid})"
        log_activity(
            actor=request.user,
            action_type=AuditLog.ActionType.CLAIM,
            target_table="documents_documentrequest",
            reference_id=doc_req.pk,
            description=f"Marked request {doc_req.tracking_code} ({doc_req.full_name}) as claimed{or_note}.",
            request=request,
        )
        send_request_notification(doc_req, "claimed")
        messages.success(request, f"Request {doc_req.tracking_code} marked as claimed{or_note}.")
        return redirect(request.POST.get("next") or "documents:approved_list")


class PrintCertificateView(RolePermissionRequiredMixin, DetailView):
    """Printable Letter-size barangay certificate with dynamic signatories & QR verification code."""

    required_permission = "documents.manage"
    model = DocumentRequest
    template_name = "documents/print_certificate.html"
    context_object_name = "doc_request"

    def get_queryset(self):
        return DocumentRequest.objects.select_related("certificate_type", "resident", "resident__zone")

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if obj.status != DocumentRequest.Status.APPROVED:
            raise PermissionDenied("Only approved document requests can be printed.")
        return obj

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        verify_path = reverse("documents:public_verify", kwargs={"token": self.object.verification_token})
        verify_url = self.request.build_absolute_uri(verify_path)
        ctx["verify_url"] = verify_url
        ctx["qr_data_uri"] = generate_qr_data_uri(verify_url)
        ctx["signatories"] = get_active_signatories()
        ctx["issue_date"] = self.object.date_issued or date.today()
        return ctx


class DocumentRequestExportCSVView(RolePermissionRequiredMixin, View):
    required_permissions = ("documents.manage", "reports.view")

    def get(self, request):
        qs = DocumentRequest.objects.select_related("certificate_type", "processed_by")
        status_filter = (request.GET.get("status") or "").strip()
        if status_filter in {s[0] for s in DocumentRequest.Status.choices}:
            qs = qs.filter(status=status_filter)
        return build_requests_csv_response(qs, filename="barangay_buaya_document_requests.csv")
