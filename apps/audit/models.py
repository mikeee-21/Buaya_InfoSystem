from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    class ActionType(models.TextChoices):
        LOGIN = "LOGIN", "Login"
        LOGOUT = "LOGOUT", "Logout"
        CREATE = "CREATE", "Create"
        UPDATE = "UPDATE", "Update"
        DELETE = "DELETE", "Delete"
        ARCHIVE = "ARCHIVE", "Archive"
        RESTORE = "RESTORE", "Restore"
        APPROVE = "APPROVE", "Approve"
        REJECT = "REJECT", "Reject"
        CLAIM = "CLAIM", "Claim"
        STATUS = "STATUS", "Status Change"

    action_type = models.CharField(max_length=20, choices=ActionType.choices, db_index=True)
    target_table = models.CharField(max_length=100, db_index=True)
    reference_id = models.PositiveBigIntegerField(null=True, blank=True)
    description = models.TextField()
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Audit Log"
        verbose_name_plural = "Audit Logs"

    def __str__(self) -> str:
        actor_label = self.actor.full_name if self.actor else "System"
        return f"[{self.action_type}] {actor_label}: {self.description[:60]}"
