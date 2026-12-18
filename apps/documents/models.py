from datetime import date
import secrets
import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone
from apps.residents.models import Resident


def generate_tracking_code() -> str:
    year = timezone.localdate().year
    token = secrets.token_hex(3).upper()
    return f"BB-{year}-{token}"


class CertificateType(models.Model):
    """Configurable barangay certificate / clearance type with soft-delete support."""

    class TemplateKind(models.TextChoices):
        RESIDENCY = "residency", "Certificate of Residency"
        CLEARANCE = "clearance", "Barangay Clearance"
        INDIGENCY = "indigency", "Certificate of Indigency"
        BUSINESS = "business", "Barangay Business Permit"
        GENERIC = "generic", "Standard / Custom Certificate"

    name = models.CharField(max_length=120, unique=True)
    template_kind = models.CharField(
        max_length=20,
        choices=TemplateKind.choices,
        default=TemplateKind.GENERIC,
    )
    description = models.TextField(blank=True)
    requirements = models.TextField(
        blank=True,
        default="Valid Government ID\nClaim Slip / Tracking Code",
        help_text="One requirement per line (shown to residents upon submission).",
    )
    fee = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    default_validity_days = models.PositiveSmallIntegerField(default=180)
    is_active = models.BooleanField(default=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_certificate_types",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @property
    def requirements_list(self) -> list[str]:
        return [line.strip() for line in self.requirements.splitlines() if line.strip()]


class DocumentRequest(models.Model):
    """End-to-end document request with tracking code, QR verification token, and audit linkage."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    class ClaimStatus(models.TextChoices):
        NOT_CLAIMED = "not_claimed", "Unclaimed"
        CLAIMED = "claimed", "Claimed"

    tracking_code = models.CharField(max_length=24, unique=True, default=generate_tracking_code, db_index=True)
    verification_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)

    certificate_type = models.ForeignKey(CertificateType, on_delete=models.PROTECT, related_name="requests")
    resident = models.ForeignKey(
        Resident,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="document_requests",
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submitted_document_requests",
    )

    # Applicant Snapshot (preserved for historical accuracy on printed certificates)
    first_name = models.CharField(max_length=60)
    middle_name = models.CharField(max_length=60, blank=True)
    last_name = models.CharField(max_length=60)
    suffix = models.CharField(max_length=15, blank=True)
    contact_number = models.CharField(max_length=15)
    email = models.EmailField(blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    place_of_birth = models.CharField(max_length=120, blank=True)
    civil_status = models.CharField(max_length=30, blank=True)
    years_resident = models.PositiveSmallIntegerField(null=True, blank=True)
    business_name = models.CharField(max_length=150, blank=True, help_text="For Business Permit requests.")
    purpose = models.TextField()

    # Workflow
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PENDING, db_index=True)
    claim_status = models.CharField(
        max_length=15, choices=ClaimStatus.choices, default=ClaimStatus.NOT_CLAIMED, db_index=True
    )
    admin_message = models.TextField(blank=True)
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="processed_requests",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    date_issued = models.DateField(null=True, blank=True)
    date_expiration = models.DateField(null=True, blank=True)
    claimed_at = models.DateTimeField(null=True, blank=True)
    or_number = models.CharField(max_length=40, blank=True, db_index=True, help_text="Official Receipt number issued upon payment/claim.")
    amount_paid = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.tracking_code} — {self.full_name} ({self.certificate_type.name})"

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name, self.suffix]
        return " ".join(p.strip() for p in parts if p and p.strip())

    @property
    def age(self) -> int | None:
        dob = self.date_of_birth or (self.resident.date_of_birth if self.resident_id else None)
        if not dob:
            return None
        today = date.today()
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    @property
    def is_expired(self) -> bool:
        return bool(self.date_expiration and date.today() > self.date_expiration)

    @property
    def zone_display(self) -> str:
        if self.resident_id and self.resident.zone_id:
            return self.resident.zone.name
        return "Barangay Buaya"
