"""Global template context processor for Barangay Profile, RBAC permissions, and live staff sidebar badges."""
from django.conf import settings
from django.db.utils import OperationalError, ProgrammingError
from apps.core.models import BarangayProfile


def barangay_context(request):
    try:
        profile = BarangayProfile.get_solo()
    except (OperationalError, ProgrammingError):
        profile = None

    user_perm_codes = set()
    sidebar_badges = {
        "pending_requests": 0,
        "unread_feedback": 0,
        "open_blotter": 0,
        "pending_incidents": 0,
    }

    if hasattr(request, "user") and request.user.is_authenticated and request.user.is_staff_account:
        try:
            user_perm_codes = request.user.get_permission_codes()
        except (OperationalError, ProgrammingError):
            user_perm_codes = set()

        try:
            from apps.blotter.models import BlotterCase, IncidentReport
            from apps.documents.models import DocumentRequest
            from apps.feedback.models import Review

            sidebar_badges = {
                "pending_requests": DocumentRequest.objects.filter(
                    status=DocumentRequest.Status.PENDING
                ).count(),
                "unread_feedback": Review.objects.filter(status=Review.Status.PENDING).count(),
                "open_blotter": BlotterCase.objects.filter(status__in=BlotterCase.OPEN_STATUSES).count(),
                "pending_incidents": IncidentReport.objects.filter(
                    status=IncidentReport.Status.PENDING
                ).count(),
            }
        except (OperationalError, ProgrammingError):
            pass

    return {
        "barangay_profile": profile,
        "user_perm_codes": user_perm_codes,
        "sidebar_badges": sidebar_badges,
        "show_demo_login": bool(getattr(settings, "DEBUG", False)),
    }
