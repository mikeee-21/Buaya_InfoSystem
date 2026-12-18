from datetime import timedelta
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone
from apps.core.uploads import SafeUploadTo, validate_safe_image


class PermissionCode(models.Model):
    """Granular domain permission grouped by module for flexible RBAC."""

    code = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=120)
    group = models.CharField(max_length=80, db_index=True)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["group", "name"]
        verbose_name = "Permission"
        verbose_name_plural = "Permissions"

    def __str__(self) -> str:
        return f"{self.group}: {self.name}"


class Role(models.Model):
    """Flexible role model: multiple admins/staff can share the same role."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_superadmin = models.BooleanField(default=False)
    permissions = models.ManyToManyField(PermissionCode, blank=True, related_name="roles")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_superadmin", "name"]

    def __str__(self) -> str:
        return self.name


class User(AbstractUser):
    """Custom Admin/Staff User replacing legacy admin_account with proper Django auth & lockout."""

    middle_name = models.CharField(max_length=50, blank=True)
    suffix = models.CharField(max_length=20, blank=True)
    contact_number = models.CharField(max_length=20, blank=True)
    avatar = models.ImageField(
        upload_to=SafeUploadTo("avatars"),
        validators=[validate_safe_image],
        blank=True,
        null=True,
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="users",
    )
    resident_profile = models.OneToOneField(
        "residents.Resident",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="portal_account",
    )
    failed_login_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_admins",
    )

    class Meta:
        ordering = ["first_name", "last_name", "username"]

    def __str__(self) -> str:
        return self.full_name or self.username

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name, self.suffix]
        joined = " ".join(p.strip() for p in parts if p and p.strip())
        return joined or self.username

    @property
    def is_super_admin(self) -> bool:
        return bool(self.is_superuser or (self.role and self.role.is_superadmin))

    @property
    def is_staff_account(self) -> bool:
        return bool(self.is_staff or self.is_super_admin)

    @property
    def is_resident_account(self) -> bool:
        return not self.is_staff_account

    @property
    def is_locked_out(self) -> bool:
        return bool(self.locked_until and self.locked_until > timezone.now())

    def get_permission_codes(self) -> set[str]:
        if hasattr(self, "_cached_perm_codes"):
            return self._cached_perm_codes
        if self.is_super_admin:
            codes = set(PermissionCode.objects.values_list("code", flat=True))
        elif self.role_id:
            codes = set(self.role.permissions.values_list("code", flat=True))
        else:
            codes = set()
        self._cached_perm_codes = codes
        return codes

    def has_perm_code(self, code: str) -> bool:
        if not self.is_active:
            return False
        if self.is_super_admin:
            return True
        return code in self.get_permission_codes()

    def record_failed_login(self) -> None:
        max_attempts = getattr(settings, "LOGIN_MAX_ATTEMPTS", 5)
        lockout_minutes = getattr(settings, "LOGIN_LOCKOUT_MINUTES", 15)
        self.failed_login_attempts += 1
        if self.failed_login_attempts >= max_attempts:
            self.locked_until = timezone.now() + timedelta(minutes=lockout_minutes)
        self.save(update_fields=["failed_login_attempts", "locked_until"])

    def reset_login_attempts(self) -> None:
        if self.failed_login_attempts or self.locked_until:
            self.failed_login_attempts = 0
            self.locked_until = None
            self.save(update_fields=["failed_login_attempts", "locked_until"])


class LoginSession(models.Model):
    """Tracks admin login/logout history (fixes legacy logout_time default bug)."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="login_sessions")
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    login_time = models.DateTimeField(default=timezone.now, db_index=True)
    logout_time = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["-login_time"]

    def __str__(self) -> str:
        return f"{self.user.username} @ {self.login_time:%Y-%m-%d %H:%M}"
