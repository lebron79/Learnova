"""Runtime probes for PDF figure/OCR pipeline (admin diagnostics)."""

from __future__ import annotations

import importlib.util
import logging

from app.config import settings

log = logging.getLogger(__name__)


def _surya_layout_importable() -> bool:
    try:
        from surya.foundation import FoundationPredictor  # noqa: F401
        from surya.layout import LayoutPredictor  # noqa: F401
        return True
    except Exception:
        return False


def _spec(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


def probe_pdf_pipeline_status() -> dict[str, object]:
    """
    Lightweight status for admin UI — does not load Surya weights or Paddle models.
    """
    notes: list[str] = []

    paddle_installed = _spec("paddleocr") and _spec("paddle")
    tesseract_pkg = _spec("pytesseract")
    tesseract_binary = False
    if tesseract_pkg:
        try:
            import pytesseract
            from app.services.tesseract_paths import apply_tesseract_cmd

            apply_tesseract_cmd()
            pytesseract.get_tesseract_version()
            tesseract_binary = True
        except Exception as exc:
            notes.append(
                f"pytesseract installed but Tesseract binary not on PATH ({exc}). "
                "Install from https://github.com/UB-Mannheim/tesseract/wiki"
            )

    if paddle_installed:
        ocr_engine = "paddleocr"
        ocr_ready = True
    elif tesseract_pkg and tesseract_binary:
        ocr_engine = "tesseract"
        ocr_ready = True
    elif tesseract_pkg:
        ocr_engine = "tesseract"
        ocr_ready = False
        if not any("Tesseract binary" in n for n in notes):
            notes.append("Install the Tesseract OCR executable and add it to PATH.")
    else:
        ocr_engine = "none"
        ocr_ready = False
        notes.append("Install paddleocr or pytesseract in the backend venv (pip install -r requirements.txt).")

    surya_importable = _surya_layout_importable()
    surya_active = settings.SURYA_LAYOUT_ENABLED and surya_importable
    if not settings.SURYA_LAYOUT_ENABLED:
        notes.append(
            "Surya layout disabled (SURYA_LAYOUT_ENABLED=false) — bitmap + OCR only; "
            "recommended on CPU (Surya is slow and mostly single-threaded)."
        )
    elif not surya_importable:
        if _spec("surya"):
            notes.append(
                "surya-ocr package present but layout import failed — check missing deps (pip install requests)."
            )
        else:
            notes.append(
                "surya-ocr not installed — figure detection uses embedded bitmap images only."
            )
    else:
        notes.append(
            "Surya layout enabled — runs on ingest (slow on CPU); bitmap extraction always runs too."
        )

    if ocr_ready:
        notes.append(f"OCR ready ({ocr_engine}) — re-upload PDFs to fill figure ocr_text and chunks.")
    else:
        notes.append("OCR off — figures save as images but figure chunks and OCR-based linking stay empty.")

    return {
        "ocr_engine": ocr_engine,
        "ocr_ready": ocr_ready,
        "paddleocr_installed": paddle_installed,
        "pytesseract_installed": tesseract_pkg,
        "tesseract_binary": tesseract_binary if tesseract_pkg else None,
        "surya_importable": surya_active,
        "surya_layout_enabled": settings.SURYA_LAYOUT_ENABLED,
        "bitmap_fallback": True,
        "notes": notes,
    }
