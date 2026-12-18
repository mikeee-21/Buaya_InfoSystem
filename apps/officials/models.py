from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from apps.residents.models import Resident


class Position(models.Model):
    """Official barangay or SK position with configurable slot limits and display order."""

    class Category(models.TextChoices):
        BARANGAY = "barangay", "Barangay Council & Executive"
        SK = "sk", "Sangguniang Kabataan (SK)"

    name = models.CharField(max_length=80, unique=True)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.BARANGAY, db_index=True)
    max_slots = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(20)],
        help_text="Maximum number of active officials allowed to hold this position simultaneously.",
    )
    rank_order = models.PositiveSmallIntegerField(default=10, help_text="Lower numbers appear first in directories.")
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_positions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category", "rank_order", "name"]

    def __str__(self) -> str:
        return self.name


class Official(models.Model):
    """Links a registered-voter Resident to an official Barangay or SK Position."""

    resident = models.ForeignKey(Resident, on_delete=models.PROTECT, related_name="official_terms")
    position = models.ForeignKey(Position, on_delete=models.PROTECT, related_name="officials")
    committee = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    start_term = models.DateField()
    end_term = models.DateField()
    is_active = models.BooleanField(default=True, db_index=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="appointed_officials",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["position__rank_order", "resident__last_name"]

    def __str__(self) -> str:
        return f"{self.resident.full_name} — {self.position.name}"

    def clean(self):
        errors = {}
        if self.start_term and self.end_term and self.end_term <= self.start_term:
            errors["end_term"] = "End of term must be later than start of term."

        if self.is_active and self.resident_id:
            if self.resident.is_archived or self.resident.status != Resident.Status.ACTIVE:
                errors["resident"] = "Only active, non-archived residents can hold an official position."
            elif not self.resident.is_voter:
                errors["resident"] = "This resident is not a registered voter. Only voters can be appointed as officials."

            # One active position per resident
            dup_res = Official.objects.filter(resident_id=self.resident_id, is_active=True)
            if self.pk:
                dup_res = dup_res.exclude(pk=self.pk)
            if dup_res.exists():
                errors["resident"] = "This resident already holds an active official position."

        if self.is_active and self.position_id:
            active_in_pos = Official.objects.filter(position_id=self.position_id, is_active=True)
            if self.pk:
                active_in_pos = active_in_pos.exclude(pk=self.pk)
            if active_in_pos.count() >= self.position.max_slots:
                errors["position"] = (
                    f"Slot limit reached: only {self.position.max_slots} active "
                    f"{self.position.name}(s) allowed."
                )

        if errors:
            raise ValidationError(errors)
