from datetime import date
from django.conf import settings
from django.db import models
from django.db.models import Q
from apps.core.uploads import SafeUploadTo, validate_safe_image


class Zone(models.Model):
    """Barangay Zone / Purok."""

    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_zones",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Zone / Purok"
        verbose_name_plural = "Zones / Puroks"

    def __str__(self) -> str:
        return self.name


class Household(models.Model):
    """Groups residents by family/dwelling with head-of-household and income classification."""

    class IncomeBracket(models.TextChoices):
        INDIGENT = "indigent", "Indigent / Low Income"
        LOWER_MIDDLE = "lower_middle", "Lower Middle Income"
        MIDDLE = "middle", "Middle Income"
        UPPER_MIDDLE = "upper_middle", "Upper Middle / High Income"

    household_number = models.CharField(max_length=30, unique=True, db_index=True)
    zone = models.ForeignKey(Zone, on_delete=models.PROTECT, related_name="households")
    address = models.CharField(max_length=200)
    household_head = models.ForeignKey(
        "Resident",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="headed_households",
    )
    income_bracket = models.CharField(
        max_length=20, choices=IncomeBracket.choices, default=IncomeBracket.LOWER_MIDDLE, db_index=True
    )
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_households",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["household_number"]

    def __str__(self) -> str:
        return f"{self.household_number} ({self.zone.name})"


class Resident(models.Model):
    """Barangay Buaya Resident Profile with clean soft-archive & accurate demographic fields."""

    class Sex(models.TextChoices):
        MALE = "Male", "Male"
        FEMALE = "Female", "Female"

    class CivilStatus(models.TextChoices):
        SINGLE = "Single", "Single"
        MARRIED = "Married", "Married"
        WIDOWED = "Widowed", "Widowed"
        SEPARATED = "Separated", "Separated"
        DIVORCED = "Divorced", "Divorced"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"

    # Identity
    photo = models.ImageField(
        upload_to=SafeUploadTo("residents"),
        validators=[validate_safe_image],
        blank=True,
        null=True,
    )
    first_name = models.CharField(max_length=60, db_index=True)
    middle_name = models.CharField(max_length=60, blank=True)
    last_name = models.CharField(max_length=60, db_index=True)
    suffix = models.CharField(max_length=15, blank=True)
    sex = models.CharField(max_length=10, choices=Sex.choices)
    date_of_birth = models.DateField(db_index=True)
    place_of_birth = models.CharField(max_length=120)
    civil_status = models.CharField(max_length=20, choices=CivilStatus.choices, default=CivilStatus.SINGLE)
    religion = models.CharField(max_length=60, default="Roman Catholic")
    nationality = models.CharField(max_length=60, default="Filipino")

    # Civic & Sectoral Classifications
    is_voter = models.BooleanField(default=False, db_index=True)
    precinct_number = models.CharField(max_length=50, blank=True)
    is_pwd = models.BooleanField(default=False, db_index=True)
    pwd_type = models.CharField(max_length=100, blank=True)
    is_solo_parent = models.BooleanField(default=False, db_index=True)

    # Address & Contact
    zone = models.ForeignKey(Zone, on_delete=models.PROTECT, related_name="residents")
    household = models.ForeignKey(
        Household,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="members",
    )
    street = models.CharField(max_length=120, blank=True)
    house_number = models.CharField(max_length=30, blank=True)
    contact_number = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True, null=True)

    # Family / Guardian
    father_name = models.CharField(max_length=120, blank=True)
    mother_name = models.CharField(max_length=120, blank=True)
    guardian_name = models.CharField(max_length=120, blank=True)
    guardian_contact = models.CharField(max_length=20, blank=True)

    # Lifecycle
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    is_archived = models.BooleanField(default=False, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="registered_residents",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["email"],
                condition=Q(email__isnull=False) & ~Q(email=""),
                name="unique_resident_non_empty_email",
            ),
        ]

    def __str__(self) -> str:
        return self.full_name

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name, self.suffix]
        return " ".join(p.strip() for p in parts if p and p.strip())

    @property
    def age(self) -> int:
        today = date.today()
        dob = self.date_of_birth
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    @property
    def is_senior(self) -> bool:
        return self.age >= 60

    @property
    def full_address(self) -> str:
        parts = [self.house_number, self.street, self.zone.name if self.zone_id else ""]
        return ", ".join(p.strip() for p in parts if p and p.strip())
