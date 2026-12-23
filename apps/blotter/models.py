import secrets
from django.conf import settings
from django.db import models
from django.utils import timezone
from apps.core.uploads import SafeUploadTo, validate_safe_image
from apps.residents.models import Resident, Zone


def generate_case_number() -> str:
    year = timezone.localdate().year
    token = secrets.token_hex(2).upper()
    return f"BLT-{year}-{token}"


def generate_incident_tracking_code() -> str:
    year = timezone.localdate().year
    token = secrets.token_hex(3).upper()
    return f"INC-{year}-{token}"


class IncidentType(models.Model):
    """Admin-configurable incident categories (soft-archived so historical reports stay intact)."""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name


class SeverityLevel(models.Model):
    """Admin-configurable severity tiers for citizen incident reports."""

    class Color(models.TextChoices):
        SLATE = "slate", "Neutral (Slate)"
        EMERALD = "emerald", "Low (Emerald)"
        AMBER = "amber", "Moderate (Amber)"
        ORANGE = "orange", "High (Orange)"
        ROSE = "rose", "Critical (Rose)"

    BADGE_CLASS_MAP = {
        Color.SLATE: "bg-slate-100 text-slate-700 border-slate-200",
        Color.EMERALD: "bg-emerald-50 text-emerald-700 border-emerald-200",
        Color.AMBER: "bg-amber-50 text-amber-800 border-amber-200",
        Color.ORANGE: "bg-orange-50 text-orange-800 border-orange-200",
        Color.ROSE: "bg-rose-100 text-rose-800 border-rose-200",
    }

    name = models.CharField(max_length=60, unique=True)
    description = models.TextField(blank=True)
    color = models.CharField(max_length=20, choices=Color.choices, default=Color.AMBER)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_critical = models.BooleanField(
        default=False,
        help_text="Flag reports with this severity in the Critical KPI card and triage alerts.",
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name

    @property
    def badge_classes(self) -> str:
        return self.BADGE_CLASS_MAP.get(self.color, self.BADGE_CLASS_MAP[self.Color.AMBER])


class BlotterCase(models.Model):
    """Katarungang Pambarangay incident / dispute record linked to clearance screening."""

    class IncidentType(models.TextChoices):
        DISPUTE = "dispute", "Dispute / Altercation"
        NOISE = "noise", "Noise / Public Nuisance"
        PROPERTY = "property", "Property / Boundary Dispute"
        THEFT = "theft", "Theft / Lost Property"
        DOMESTIC = "domestic", "Domestic / Family Matter"
        OTHER = "other", "Other Incident"

    class Status(models.TextChoices):
        FILED = "filed", "Filed (Open)"
        MEDIATION = "mediation", "Under Mediation"
        SETTLED = "settled", "Settled / Amicably Resolved"
        ESCALATED = "escalated", "Escalated (CFA / PNP)"
        DISMISSED = "dismissed", "Dismissed"

    OPEN_STATUSES = (Status.FILED, Status.MEDIATION, Status.ESCALATED)

    case_number = models.CharField(max_length=24, unique=True, default=generate_case_number, db_index=True)
    incident_type = models.CharField(max_length=20, choices=IncidentType.choices, default=IncidentType.DISPUTE)
    complainant_name = models.CharField(max_length=120)
    complainant_resident = models.ForeignKey(
        Resident,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="blotter_complaints",
    )
    respondent_name = models.CharField(max_length=120, db_index=True)
    respondent_alias = models.CharField(max_length=80, blank=True)
    respondent_resident = models.ForeignKey(
        Resident,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="blotter_respondents",
    )
    incident_date = models.DateField(db_index=True)
    incident_location = models.CharField(max_length=150)
    narrative = models.TextField()
    witnesses = models.TextField(blank=True, help_text="Names or details of witnesses, if any.")
    actions_taken = models.TextField(blank=True, help_text="Immediate barangay actions taken.")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.FILED, db_index=True)
    hearing_date = models.DateField(null=True, blank=True)
    resolution_notes = models.TextField(blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_blotters",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-incident_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.case_number} — {self.respondent_name} ({self.get_status_display()})"

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN_STATUSES


class IncidentReport(models.Model):
    """Citizen-submitted or staff walk-in incident report with progress tracking & optional photo evidence."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Review"
        VERIFIED = "verified", "Verified / Action in Progress"
        RESOLVED = "resolved", "Resolved"
        DISMISSED = "dismissed", "Dismissed"
        CONVERTED = "converted", "Converted to Official Blotter"

    class Gender(models.TextChoices):
        UNKNOWN = "Unknown", "Unknown"
        MALE = "Male", "Male"
        FEMALE = "Female", "Female"

    ACTIVE_STATUSES = (Status.PENDING, Status.VERIFIED)

    tracking_code = models.CharField(
        max_length=24,
        unique=True,
        default=generate_incident_tracking_code,
        db_index=True,
    )

    # Reporter details (supports both guests and authenticated residents)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submitted_incident_reports",
    )
    reporter_resident = models.ForeignKey(
        Resident,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="filed_incident_reports",
    )
    reporter_name = models.CharField(max_length=120)
    reporter_contact = models.CharField(max_length=20)
    reporter_email = models.EmailField(blank=True)
    relation_to_incident = models.CharField(
        max_length=60,
        blank=True,
        help_text="e.g., Victim, Witness, Concerned Resident",
    )

    # Optional respondent / person involved
    respondent_resident = models.ForeignKey(
        Resident,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="incident_reports_against",
    )
    respondent_name = models.CharField(max_length=120, blank=True)
    respondent_alias = models.CharField(max_length=80, blank=True)
    respondent_age = models.PositiveSmallIntegerField(null=True, blank=True)
    respondent_gender = models.CharField(max_length=20, choices=Gender.choices, default=Gender.UNKNOWN)
    respondent_address = models.CharField(max_length=200, blank=True)

    # Incident details
    incident_type = models.ForeignKey(
        IncidentType,
        on_delete=models.PROTECT,
        related_name="reports",
    )
    severity = models.ForeignKey(
        SeverityLevel,
        on_delete=models.PROTECT,
        related_name="reports",
    )
    zone = models.ForeignKey(
        Zone,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="incident_reports",
    )
    incident_date = models.DateField(db_index=True)
    incident_time = models.TimeField(null=True, blank=True)
    incident_location = models.CharField(max_length=200)
    narrative = models.TextField()
    evidence_image = models.ImageField(
        upload_to=SafeUploadTo("incidents"),
        validators=[validate_safe_image],
        null=True,
        blank=True,
    )

    # Workflow & Action Tracking
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    admin_remarks = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_incident_reports",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    is_admin_filed = models.BooleanField(default=False)
    blotter_case = models.OneToOneField(
        BlotterCase,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="source_incident_report",
    )

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.tracking_code} — {self.incident_type.name} ({self.get_status_display()})"

    @property
    def status_badge_classes(self) -> str:
        mapping = {
            self.Status.PENDING: "bg-amber-50 text-amber-800 border-amber-200",
            self.Status.VERIFIED: "bg-sky-50 text-sky-700 border-sky-200",
            self.Status.RESOLVED: "bg-emerald-50 text-emerald-700 border-emerald-200",
            self.Status.DISMISSED: "bg-slate-100 text-slate-600 border-slate-200",
            self.Status.CONVERTED: "bg-violet-50 text-violet-700 border-violet-200",
        }
        return mapping.get(self.status, "bg-slate-100 text-slate-700 border-slate-200")

    @property
    def progress_step(self) -> int:
        if self.status == self.Status.PENDING:
            return 1
        if self.status == self.Status.VERIFIED:
            return 2
        return 3
