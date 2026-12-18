"""Helpers for pulling active Barangay signatories (Punong Barangay & Secretary) dynamically."""
from django.db.models import Q
from apps.officials.models import Official


def get_active_signatories() -> dict[str, Official | None]:
    """Return active Punong Barangay / Captain and Barangay Secretary for printed documents."""
    active = Official.objects.select_related("resident", "position").filter(
        is_active=True, resident__is_archived=False
    )
    captain = active.filter(
        Q(position__name__icontains="captain") | Q(position__name__icontains="punong barangay")
    ).first()
    secretary = active.filter(position__name__icontains="secretary").first()
    return {"captain": captain, "secretary": secretary}
