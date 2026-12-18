"""Centralized audit logging service."""
import logging
from apps.audit.models import AuditLog

logger = logging.getLogger(__name__)


def get_client_ip(request) -> str | None:
    if request is None:
        return None
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_activity(
    *,
    actor,
    action_type: str,
    target_table: str,
    reference_id: int | None = None,
    description: str = "",
    request=None,
) -> AuditLog | None:
    """Safely record an audit log entry without breaking the calling workflow."""
    try:
        return AuditLog.objects.create(
            actor=actor if getattr(actor, "is_authenticated", False) else None,
            action_type=action_type,
            target_table=target_table,
            reference_id=reference_id,
            description=description,
            ip_address=get_client_ip(request),
        )
    except Exception:
        logger.exception("Failed to write AuditLog entry.")
        return None
