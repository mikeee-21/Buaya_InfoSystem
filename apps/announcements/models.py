import random
from django.conf import settings
from django.db import models
from django.db.models import Q
from apps.core.uploads import SafeUploadTo, validate_safe_image

ALIAS_COLORS = ["Ruby", "Emerald", "Sapphire", "Topaz", "Amber", "Coral", "Jade"]
ALIAS_ANIMALS = ["Fox", "Owl", "Dolphin", "Eagle", "Panda", "Heron", "Turtle"]


def generate_guest_alias() -> str:
    return f"{random.choice(ALIAS_COLORS)} {random.choice(ALIAS_ANIMALS)}"


class AnnouncementType(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Announcement(models.Model):
    title = models.CharField(max_length=150)
    description = models.TextField()
    announcement_type = models.ForeignKey(
        AnnouncementType, on_delete=models.PROTECT, related_name="announcements"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="announcements"
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title


class AnnouncementImage(models.Model):
    announcement = models.ForeignKey(Announcement, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(
        upload_to=SafeUploadTo("announcements"),
        validators=[validate_safe_image],
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def delete(self, *args, **kwargs):
        storage = self.image.storage if self.image else None
        name = self.image.name if self.image else None
        super().delete(*args, **kwargs)
        if storage and name and storage.exists(name):
            storage.delete(name)


class AnnouncementComment(models.Model):
    announcement = models.ForeignKey(Announcement, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="announcement_comments"
    )
    guest_alias = models.CharField(max_length=60, blank=True)
    body = models.TextField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def display_author(self) -> str:
        if self.author_id:
            if self.author.is_staff_account:
                return f"Off. {self.author.full_name}"
            return f"{self.author.full_name} (Resident)"
        return self.guest_alias or "Anonymous Resident"


class AnnouncementLike(models.Model):
    announcement = models.ForeignKey(Announcement, on_delete=models.CASCADE, related_name="likes")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="announcement_likes"
    )
    session_key = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["announcement", "user"],
                condition=Q(user__isnull=False),
                name="unique_announcement_user_like",
            ),
            models.UniqueConstraint(
                fields=["announcement", "session_key"],
                condition=Q(user__isnull=True) & ~Q(session_key=""),
                name="unique_announcement_session_like",
            ),
        ]
