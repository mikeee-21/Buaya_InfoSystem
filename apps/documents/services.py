"""Document request services: server-side resident matching, email notifications, QR codes & CSV export."""
import base64
import csv
from io import BytesIO
import logging
from django.conf import settings
from django.core.mail import send_mail
from django.http import HttpResponse
import qrcode
from apps.documents.models import DocumentRequest
from apps.residents.models import Resident

logger = logging.getLogger(__name__)


def match_resident_server_side(*, first_name: str, last_name: str, date_of_birth=None) -> Resident | None:
    """Safely link a document request to an active resident record server-side (no enumeration)."""
    qs = Resident.objects.filter(
        is_archived=False,
        first_name__iexact=first_name.strip(),
        last_name__iexact=last_name.strip(),
    )
    if date_of_birth:
        exact = qs.filter(date_of_birth=date_of_birth).first()
        if exact:
            return exact
    return qs.first() if qs.count() == 1 else None


def send_request_notification(doc_request: DocumentRequest, event: str) -> bool:
    """Send status email notifications when resident provided an email address."""
    if not doc_request.email:
        return False

    subject_map = {
        "submitted": f"[{doc_request.tracking_code}] Document Request Received — Barangay Buaya",
        "approved": f"[{doc_request.tracking_code}] Document Request Approved — Ready for Pickup",
        "rejected": f"[{doc_request.tracking_code}] Document Request Update — Action Needed",
        "claimed": f"[{doc_request.tracking_code}] Document Claimed — Barangay Buaya",
    }
    subject = subject_map.get(event, f"[{doc_request.tracking_code}] Barangay Buaya Request Update")

    lines = [
        f"Hello {doc_request.full_name},",
        "",
        f"Tracking Code: {doc_request.tracking_code}",
        f"Document Type: {doc_request.certificate_type.name}",
        f"Current Status: {doc_request.get_status_display()}",
    ]
    if event == "submitted":
        lines.append("Your request has been received and is queued for review by Barangay Buaya staff.")
    elif event == "approved":
        lines.append("Good news! Your document request has been APPROVED and is ready for pickup at the Barangay Hall.")
        if doc_request.date_issued:
            lines.append(f"Date Issued: {doc_request.date_issued:%B %d, %Y}")
        if doc_request.date_expiration:
            lines.append(f"Valid Until: {doc_request.date_expiration:%B %d, %Y}")
    elif event == "rejected":
        lines.append("Unfortunately, your document request could not be approved at this time.")
    elif event == "claimed":
        lines.append("This confirms that your barangay document has been marked as CLAIMED.")

    if doc_request.admin_message:
        lines.extend(["", f"Staff Note: {doc_request.admin_message}"])

    lines.extend(["", "Thank you,", "Barangay Buaya Information System"])

    try:
        send_mail(
            subject=subject,
            message="\n".join(lines),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[doc_request.email],
            fail_silently=False,
        )
        return True
    except Exception:
        logger.exception("Failed sending document request email for %s", doc_request.tracking_code)
        return False


def generate_qr_data_uri(url: str) -> str:
    """Generate a compact PNG base64 data URI QR code for printed certificates."""
    qr = qrcode.QRCode(version=1, box_size=4, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0f172a", back_color="white")
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def build_requests_csv_response(queryset, filename: str = "document_requests.csv") -> HttpResponse:
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(
        [
            "Tracking Code",
            "Applicant Name",
            "Matched Resident ID",
            "Certificate Type",
            "Purpose",
            "Contact",
            "Email",
            "Status",
            "Claim Status",
            "Date Requested",
            "Date Issued",
            "Date Expiration",
            "Processed By",
        ]
    )
    for req in queryset:
        writer.writerow(
            [
                req.tracking_code,
                req.full_name,
                req.resident_id or "",
                req.certificate_type.name,
                req.purpose,
                req.contact_number,
                req.email,
                req.get_status_display(),
                req.get_claim_status_display(),
                req.created_at.strftime("%Y-%m-%d %H:%M"),
                req.date_issued.isoformat() if req.date_issued else "",
                req.date_expiration.isoformat() if req.date_expiration else "",
                req.processed_by.full_name if req.processed_by_id else "",
            ]
        )
    return response
