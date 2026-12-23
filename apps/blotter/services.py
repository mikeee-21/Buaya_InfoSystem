"""Cross-module Barangay Clearance screening & Incident Report workflow services."""
import logging
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from apps.blotter.models import BlotterCase, IncidentReport

logger = logging.getLogger(__name__)


def get_open_blotter_cases_for_applicant(*, resident=None, first_name: str = "", last_name: str = "") -> QuerySet[BlotterCase]:
    """Return any open blotter cases where the applicant is listed as a respondent."""
    qs = BlotterCase.objects.filter(status__in=BlotterCase.OPEN_STATUSES)
    cond = Q()
    if resident is not None:
        cond |= Q(respondent_resident=resident)
    full = f"{first_name.strip()} {last_name.strip()}".strip()
    if full:
        cond |= Q(respondent_name__icontains=full)
    elif last_name.strip():
        cond |= Q(respondent_name__icontains=last_name.strip())
    if not cond:
        return BlotterCase.objects.none()
    return qs.filter(cond).distinct()


def guess_blotter_incident_type(category_name: str) -> str:
    """Map a configurable IncidentType name to a structured BlotterCase.IncidentType value."""
    name = (category_name or "").lower()
    if "noise" in name or "nuisance" in name or "karaoke" in name:
        return BlotterCase.IncidentType.NOISE
    if "property" in name or "boundary" in name or "land" in name or "trespass" in name:
        return BlotterCase.IncidentType.PROPERTY
    if "theft" in name or "robbery" in name or "stole" in name or "lost" in name:
        return BlotterCase.IncidentType.THEFT
    if "domestic" in name or "family" in name:
        return BlotterCase.IncidentType.DOMESTIC
    if "dispute" in name or "altercation" in name or "fight" in name or "harass" in name:
        return BlotterCase.IncidentType.DISPUTE
    return BlotterCase.IncidentType.OTHER


@transaction.atomic
def convert_incident_to_blotter(
    *,
    report: IncidentReport,
    actor,
    blotter_incident_type: str,
    complainant_name: str,
    respondent_name: str,
    respondent_alias: str = "",
    witnesses: str = "",
    actions_taken: str = "",
    hearing_date=None,
) -> BlotterCase:
    """Atomically promote a verified IncidentReport into an official Katarungang Pambarangay BlotterCase."""
    if report.blotter_case_id:
        return report.blotter_case

    case = BlotterCase.objects.create(
        incident_type=blotter_incident_type,
        complainant_resident=report.reporter_resident,
        complainant_name=complainant_name.strip() or report.reporter_name,
        respondent_resident=report.respondent_resident,
        respondent_name=respondent_name.strip() or report.respondent_name or "Unidentified Respondent",
        respondent_alias=(respondent_alias or report.respondent_alias).strip(),
        incident_date=report.incident_date,
        incident_location=report.incident_location[:150],
        narrative=report.narrative,
        witnesses=witnesses.strip(),
        actions_taken=actions_taken.strip(),
        status=BlotterCase.Status.FILED,
        hearing_date=hearing_date,
        resolution_notes=f"Escalated from Incident Report {report.tracking_code}.",
        recorded_by=actor,
    )

    system_note = f"[System] Converted to Official Blotter Case {case.case_number}."
    remarks = (report.admin_remarks or "").strip()
    report.admin_remarks = f"{remarks}\n{system_note}".strip() if remarks else system_note
    report.blotter_case = case
    report.status = IncidentReport.Status.CONVERTED
    report.reviewed_by = actor
    report.resolved_at = timezone.now()
    report.save(
        update_fields=["admin_remarks", "blotter_case", "status", "reviewed_by", "resolved_at", "updated_at"]
    )
    return case


def send_incident_status_email(report: IncidentReport, *, is_new: bool = False) -> None:
    """Send an optional email confirmation or status update when the reporter supplied an email."""
    if not report.reporter_email:
        return
    try:
        if is_new:
            subject = f"Incident Report Received — {report.tracking_code}"
            body = (
                f"Hello {report.reporter_name},\n\n"
                f"Your incident report ({report.incident_type.name}) has been received by Barangay Buaya.\n"
                f"Tracking Code: {report.tracking_code}\n"
                f"Current Status: {report.get_status_display()}\n\n"
                f"Use your tracking code anytime on the Barangay Buaya portal to check for updates and barangay actions.\n"
            )
        else:
            subject = f"Update on Incident Report {report.tracking_code}"
            remarks = report.admin_remarks or "No additional remarks provided."
            body = (
                f"Hello {report.reporter_name},\n\n"
                f"Your incident report {report.tracking_code} ({report.incident_type.name}) has been updated.\n"
                f"New Status: {report.get_status_display()}\n"
                f"Barangay Action / Remarks:\n{remarks}\n\n"
                f"Thank you for helping keep Barangay Buaya safe.\n"
            )
        send_mail(
            subject=subject,
            message=body,
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@barangaybuaya.local"),
            recipient_list=[report.reporter_email],
            fail_silently=True,
        )
    except Exception:
        logger.exception("Failed to send incident email notification for %s", report.tracking_code)
