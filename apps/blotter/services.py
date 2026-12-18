"""Cross-module Barangay Clearance screening against open Katarungang Pambarangay blotter cases."""
from django.db.models import Q, QuerySet
from apps.blotter.models import BlotterCase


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
