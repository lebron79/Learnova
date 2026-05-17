"""Resolve Tesseract executable on Windows/macOS/Linux."""

from __future__ import annotations

from pathlib import Path

from app.config import settings

_DEFAULT_WINDOWS_PATHS = (
    Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
    Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
)


def resolve_tesseract_cmd() -> str | None:
    if settings.TESSERACT_CMD:
        configured = Path(settings.TESSERACT_CMD)
        if configured.is_file():
            return str(configured)
    for candidate in _DEFAULT_WINDOWS_PATHS:
        if candidate.is_file():
            return str(candidate)
    return None


def apply_tesseract_cmd() -> bool:
    """Point pytesseract at tesseract.exe if found. Returns True when configured."""
    cmd = resolve_tesseract_cmd()
    if not cmd:
        return False
    import pytesseract

    pytesseract.pytesseract.tesseract_cmd = cmd
    return True
