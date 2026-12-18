"""Secure file upload helpers: UUID naming, extension allowlist, and size/image validation."""
import os
import uuid
from django.core.exceptions import ValidationError
from PIL import Image

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB


def validate_safe_image(uploaded_file):
    """Ensure uploaded file is a genuine, safely-sized image with an allowlisted extension."""
    if not uploaded_file:
        return
    if uploaded_file.size > MAX_IMAGE_SIZE_BYTES:
        raise ValidationError("Image file size must not exceed 5 MB.")

    ext = os.path.splitext(uploaded_file.name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError("Only JPG, PNG, and WEBP images are allowed.")

    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as img:
            img.verify()
        uploaded_file.seek(0)
    except Exception as exc:
        raise ValidationError("The uploaded file is not a valid image.") from exc


class SafeUploadTo:
    """Callable upload_to path generator that strips user-supplied filenames."""

    def __init__(self, subdir: str):
        self.subdir = subdir.strip("/")

    def __call__(self, instance, filename: str) -> str:
        ext = os.path.splitext(filename)[1].lower()
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            ext = ".jpg"
        return f"{self.subdir}/{uuid.uuid4().hex}{ext}"

    def deconstruct(self):
        return ("apps.core.uploads.SafeUploadTo", [self.subdir], {})
