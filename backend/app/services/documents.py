"""Uploaded discharge documents: validation, storage and retrieval.

Files live outside the web root under DOCUMENT_STORAGE_PATH as
``<uuid>/<sha256><ext>``. The original filename is kept only in the database and
is never used to build a filesystem path, so path traversal is impossible.
"""

from __future__ import annotations

import hashlib
import io
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings

ALLOWED_CONTENT_TYPES = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
}

# Phone cameras often produce these; they are converted to JPEG before storage
# because the database only accepts PDF/JPEG/PNG.
PHONE_IMAGE_TYPES = {"image/heic", "image/heif", "image/webp"}

_MAGIC = {
    "application/pdf": b"%PDF",
    "image/jpeg": b"\xff\xd8\xff",
    "image/png": b"\x89PNG\r\n\x1a\n",
}


class InvalidDocument(Exception):
    """Declared type, magic bytes or content do not agree."""


class DocumentTooLarge(Exception):
    """The upload exceeds MAX_UPLOAD_MB."""


@dataclass
class StoredDocument:
    stored_path: str
    sha256: str
    size_bytes: int
    content_type: str


def storage_root() -> Path:
    return Path(settings.DOCUMENT_STORAGE_PATH).resolve()


def _looks_like(content_type: str, data: bytes) -> bool:
    magic = _MAGIC.get(content_type)
    return magic is not None and data.startswith(magic)


def _verify_image(data: bytes) -> None:
    """Let Pillow confirm the image really decodes (a PDF header is not enough)."""
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as image:
            image.verify()
    except Exception as exc:  # noqa: BLE001 - any decode failure is invalid input
        raise InvalidDocument("The image file could not be read") from exc


def to_jpeg(data: bytes) -> bytes:
    """Decode a phone photo (HEIC/HEIF/WebP) and re-encode it as JPEG."""
    try:
        import pillow_heif

        pillow_heif.register_heif_opener()
    except Exception:  # noqa: BLE001 - optional support
        pass
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as image:
            rgb = image.convert("RGB")
            output = io.BytesIO()
            rgb.save(output, format="JPEG", quality=92)
            return output.getvalue()
    except Exception as exc:  # noqa: BLE001 - unreadable photo
        raise InvalidDocument("The photo could not be read") from exc


def store_document(*, filename: str, declared_type: str, data: bytes) -> StoredDocument:
    """Validate and persist an uploaded file. Raises InvalidDocument/TooLarge."""
    content_type = (declared_type or "").split(";")[0].strip().lower()
    if content_type in PHONE_IMAGE_TYPES:
        if len(data) > settings.max_upload_bytes:
            raise DocumentTooLarge(f"Files must be {settings.MAX_UPLOAD_MB} MB or smaller")
        data = to_jpeg(data)
        content_type = "image/jpeg"
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise InvalidDocument("Only PDF, JPG or PNG documents are accepted")
    if len(data) == 0:
        raise InvalidDocument("The uploaded file is empty")
    if len(data) > settings.max_upload_bytes:
        raise DocumentTooLarge(f"Files must be {settings.MAX_UPLOAD_MB} MB or smaller")
    if not _looks_like(content_type, data):
        # A renamed .exe or a spoofed content type ends here.
        raise InvalidDocument("The file content does not match its type")
    if content_type in ("image/jpeg", "image/png"):
        _verify_image(data)

    digest = hashlib.sha256(data).hexdigest()
    extension = ALLOWED_CONTENT_TYPES[content_type]
    folder = storage_root() / str(uuid.uuid4())
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{digest}{extension}"
    path.write_bytes(data)

    return StoredDocument(
        stored_path=str(path),
        sha256=digest,
        size_bytes=len(data),
        content_type=content_type,
    )


def resolve_stored_path(stored_path: str) -> Path:
    """Return the stored file, refusing anything outside the storage root."""
    root = storage_root()
    path = Path(stored_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise FileNotFoundError("Stored document is missing")
    return path


def delete_stored_file(stored_path: str) -> None:
    try:
        path = resolve_stored_path(stored_path)
    except FileNotFoundError:
        return
    path.unlink(missing_ok=True)
    # Remove the now-empty per-upload folder.
    try:
        path.parent.rmdir()
    except OSError:
        pass


def safe_download_name(original: str) -> str:
    """A filename safe for Content-Disposition (no path separators)."""
    name = Path(original or "document").name
    cleaned = "".join(ch for ch in name if ch not in '\\/:*?"<>|').strip()
    return cleaned or "document"
