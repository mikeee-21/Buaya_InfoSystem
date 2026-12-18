import secrets
from django.conf import settings
from django.db import models
from django.utils import timezone
from apps.residents.models import Resident


def generate_case_number() -> str:
    year = timezone.localdate().year
    token = secrets.token_hex(2).upper()
    return f"BLT-{year}-{token}"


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
