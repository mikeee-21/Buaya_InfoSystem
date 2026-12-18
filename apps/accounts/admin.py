from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from apps.accounts.models import LoginSession, PermissionCode, Role, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        (
            "Barangay Profile & Security",
            {
                "fields": (
                    "middle_name",
                    "suffix",
                    "contact_number",
                    "avatar",
                    "role",
                    "failed_login_attempts",
                    "locked_until",
                    "created_by",
                )
            },
        ),
    )
    list_display = ("username", "full_name", "email", "role", "is_active", "is_super_admin")


admin.site.register(Role)
admin.site.register(PermissionCode)
admin.site.register(LoginSession)
