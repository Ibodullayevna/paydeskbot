"""Validation and private delivery of uploaded files."""

import uuid
from pathlib import PurePath

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.http import FileResponse
from PIL import Image

from .errors import DomainError, NotFoundError

IMAGE_FORMATS = {
    "JPEG": ("image/jpeg", ".jpg"),
    "PNG": ("image/png", ".png"),
    "WEBP": ("image/webp", ".webp"),
}
CONTENT_TYPES = {ext: mime for mime, ext in IMAGE_FORMATS.values()} | {".pdf": "application/pdf"}


def validate_upload(upload: UploadedFile, *, images_only: bool = False) -> str:
    """Check size and real content (not the client's claimed type). Returns the safe extension."""
    if upload.size > settings.MAX_UPLOAD_BYTES:
        limit = settings.MAX_UPLOAD_BYTES // (1024 * 1024)
        raise DomainError(f"Fayl hajmi {limit} MB dan oshmasligi kerak.", "file_too_large")
    upload.seek(0)
    head = upload.read(5)
    upload.seek(0)
    if head == b"%PDF-" and not images_only:
        return ".pdf"
    try:
        with Image.open(upload, formats=list(IMAGE_FORMATS)) as image:
            image.verify()
            extension = IMAGE_FORMATS[image.format][1]
    except Exception as exc:
        allowed = "JPG, PNG yoki WEBP" if images_only else "JPG, PNG, WEBP yoki PDF"
        raise DomainError(f"Faqat {allowed} fayl yuklash mumkin.", "file_type") from exc
    upload.seek(0)
    return extension


def store_name(folder: str, extension: str) -> str:
    return f"{folder}/{uuid.uuid4().hex}{extension}"


def private_file_response(field_file) -> FileResponse:
    if not field_file:
        raise NotFoundError("Fayl topilmadi.")
    try:
        handle = field_file.open("rb")
    except FileNotFoundError as exc:
        raise NotFoundError("Fayl topilmadi.") from exc
    content_type = CONTENT_TYPES.get(PurePath(field_file.name).suffix, "application/octet-stream")
    response = FileResponse(handle, content_type=content_type)
    response["Cache-Control"] = "private, max-age=300"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response
