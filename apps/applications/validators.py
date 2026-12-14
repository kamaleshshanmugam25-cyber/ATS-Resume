"""Secure resume upload validation (extension, size, and magic-byte/content verification)."""
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError


def validate_resume_file(uploaded_file) -> None:
    """Validate uploaded resume extension, size (<= 5 MB), and file signature."""
    if not uploaded_file:
        raise ValidationError("No file provided.")

    filename = getattr(uploaded_file, "name", "")
    ext = Path(filename).suffix.lower()
    if ext not in settings.ALLOWED_RESUME_EXTENSIONS:
        raise ValidationError(
            f"Unsupported file type '{ext}'. Only PDF and DOCX files are allowed."
        )

    if uploaded_file.size > settings.MAX_UPLOAD_SIZE_BYTES:
        raise ValidationError(
            f"File '{filename}' exceeds the maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    if uploaded_file.size == 0:
        raise ValidationError(f"File '{filename}' is empty.")

    # Verify magic bytes (never trust extension or Content-Type header alone)
    pos = uploaded_file.tell() if hasattr(uploaded_file, "tell") else 0
    if hasattr(uploaded_file, "seek"):
        uploaded_file.seek(0)
    header = uploaded_file.read(8)
    if hasattr(uploaded_file, "seek"):
        uploaded_file.seek(pos)

    if ext == ".pdf" and not header.startswith(b"%PDF"):
        raise ValidationError(f"File '{filename}' does not appear to be a valid PDF document.")

    if ext == ".docx" and not header.startswith(b"PK\x03\x04"):
        raise ValidationError(f"File '{filename}' does not appear to be a valid DOCX document.")
