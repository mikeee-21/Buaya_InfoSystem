from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class CalendarEvent(models.Model):
    """Timezone-safe local barangay event (eliminates the legacy UTC +8h shift bug)."""

    COLOR_CHOICES = [
        ("#146e55", "Emerald (Community)"),
        ("#2563eb", "Blue (General)"),
        ("#d97706", "Amber (Health / Aid)"),
        ("#dc2626", "Red (Urgent / Advisory)"),
        ("#7c3aed", "Purple (SK / Youth)"),
    ]

    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    event_date = models.DateField(db_index=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    color = models.CharField(max_length=20, choices=COLOR_CHOICES, default="#146e55")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="calendar_events",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["event_date", "start_time"]

    def __str__(self) -> str:
        return f"{self.title} ({self.event_date})"

    def clean(self):
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError({"end_time": "End time must be later than start time."})
