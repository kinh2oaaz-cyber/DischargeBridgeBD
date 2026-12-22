"""Text extraction from uploaded documents (PDF text layer, OCR for images).

Honest failure: when OCR is unavailable or a PDF has no text layer, callers get
`NeedsManualText` and the UI asks the user to type the text - the system never
pretends it read a document.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[3]
TESSDATA_DIR = BACKEND_ROOT / "tessdata"
_WINDOWS_TESSERACT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")


class NeedsManualText(Exception):
    """No text could be read automatically; the user must enter it."""


def _tesseract_cmd() -> str | None:
    found = shutil.which("tesseract")
    if found:
        return found
    if _WINDOWS_TESSERACT.is_file():
        return str(_WINDOWS_TESSERACT)
    return None


def ocr_available() -> bool:
    return _tesseract_cmd() is not None


def available_languages() -> list[str]:
    if TESSDATA_DIR.is_dir():
        return sorted(path.stem for path in TESSDATA_DIR.glob("*.traineddata"))
    return []


def _pdf_text(path: Path) -> str:
    import pdfplumber

    chunks: list[str] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            chunks.append(page.extract_text() or "")
    return "\n".join(chunks).strip()


def _image_text(path: Path) -> str:
    cmd = _tesseract_cmd()
    if cmd is None:
        raise NeedsManualText(
            "Automatic reading of images is not available on this server. Please type the text instead."
        )
    import pytesseract
    from PIL import Image

    pytesseract.pytesseract.tesseract_cmd = cmd
    if TESSDATA_DIR.is_dir():
        os.environ.setdefault("TESSDATA_PREFIX", str(TESSDATA_DIR))
    languages = available_languages()
    lang = "ben+eng" if "ben" in languages and "eng" in languages else "eng"
    with Image.open(path) as image:
        text = pytesseract.image_to_string(image, lang=lang)
    return text.strip()


def extract_text(path: str, content_type: str) -> tuple[str, str | None]:
    """Return (text, engine). Raises NeedsManualText when it cannot read."""
    file_path = Path(path)
    if content_type == "application/pdf":
        text = _pdf_text(file_path)
        if not text:
            raise NeedsManualText(
                "This PDF contains scanned pages without a text layer. Please type the text instead."
            )
        return text, "pdfplumber"
    if content_type in ("image/jpeg", "image/png"):
        text = _image_text(file_path)
        if not text:
            raise NeedsManualText(
                "No readable text was found in the image. Please type the text instead."
            )
        return text, "tesseract"
    raise NeedsManualText("This file type cannot be read automatically.")
