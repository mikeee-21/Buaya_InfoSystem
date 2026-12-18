from datetime import time
from django.db import models
from apps.core.uploads import SafeUploadTo, validate_safe_image


class BarangayProfile(models.Model):
    """Singleton profile storing Barangay Buaya identity, office hours, and mission/vision."""

    name = models.CharField(max_length=120, default="Barangay Buaya")
    barangay = models.CharField(max_length=100, default="Buaya")
    municipality = models.CharField(max_length=100, default="Lapu-Lapu City")
    province = models.CharField(max_length=100, default="Cebu")
    zip_code = models.CharField(max_length=10, default="6015")
    email = models.EmailField(default="barangaybuaya@lapulapucity.gov.ph")
    cellphone = models.CharField(max_length=25, default="09171234567")
    telephone = models.CharField(max_length=25, blank=True, default="(032) 340-0000")
    available_start_day = models.CharField(max_length=20, default="Monday")
    available_end_day = models.CharField(max_length=20, default="Friday")
    available_start_time = models.TimeField(default=time(8, 0))
    available_end_time = models.TimeField(default=time(17, 0))
    mission = models.TextField(
        default=(
            "To deliver transparent, efficient, and people-centered barangay services "
            "that uplift the well-being, safety, and progress of every resident of Barangay Buaya."
        )
    )
    vision = models.TextField(
        default=(
            "A peaceful, resilient, and digitally empowered Barangay Buaya where every "
            "constituent has seamless access to public records, community programs, and local governance."
        )
    )
    logo = models.ImageField(
        upload_to=SafeUploadTo("barangay"),
        validators=[validate_safe_image],
        blank=True,
        null=True,
    )
    map_embed_url = models.URLField(
        max_length=500,
        blank=True,
        default=(
            "https://www.google.com/maps/embed?pb=!1m18!1m12!1m3!1d15701.855913786416!"
            "123.9901!2d10.3157!2m3!1f0!2f0!3f0!3m2!1i1024!2i768!4f13.1!3m3!1m2!1s0x33a997"
            "!2sBuaya%2C%20Lapu-Lapu%20City%2C%20Cebu!5e0!3m2!1sen!2sph!4v1700000000000"
        ),
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Barangay Profile"
        verbose_name_plural = "Barangay Profile"

    def __str__(self) -> str:
        return f"{self.name}, {self.municipality}"

    @property
    def full_address(self) -> str:
        return f"Barangay {self.barangay}, {self.municipality}, {self.province} {self.zip_code}"

    @property
    def office_hours_display(self) -> str:
        start_t = self.available_start_time.strftime("%I:%M %p").lstrip("0")
        end_t = self.available_end_time.strftime("%I:%M %p").lstrip("0")
        return f"{self.available_start_day} – {self.available_end_day}, {start_t} – {end_t}"

    @classmethod
    def get_solo(cls) -> "BarangayProfile":
        obj = cls.objects.first()
        if obj is None:
            obj = cls.objects.create()
        return obj
