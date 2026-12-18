from django.contrib import admin
from apps.audit.models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "action_type", "actor", "target_table", "reference_id")
    list_filter = ("action_type", "target_table")
    search_fields = ("description", "actor__username")
