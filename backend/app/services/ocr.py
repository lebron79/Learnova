"""
OCR engine abstraction — Phase 3.

Engine priority:
  1. PaddleOCR  (paddlepaddle + paddleocr required)
  2. Tesseract  (pytesseract + Tesseract binary required)
  3. No-op      (returns empty string — processing continues without OCR)

Both engines are *lazily* initialised on first use so the server starts fast
even if model weights haven't been downloaded yet.
"""

from __future__ import annotations

import io
import logging
from typing import Protocol, runtime_checkable

log = logging.getLogger(__name__)


# ── Engine protocol ────────────────────────────────────────────────────────────

@runtime_checkable
class OcrEngine(Protocol):
    def ocr_bytes(self, image_bytes: bytes) -> str: ...


# ── PaddleOCR engine ───────────────────────────────────────────────────────────

class _PaddleEngine:
    """Wraps PaddleOCR. Models are downloaded on first ocr_bytes() call."""

    def __init__(self) -> None:
        from paddleocr import PaddleOCR  # validate importability at construction
        self._ocr_instance: "PaddleOCR | None" = None

    def _get_ocr(self):
        if self._ocr_instance is None:
            from paddleocr import PaddleOCR
            self._ocr_instance = PaddleOCR(
                use_angle_cls=True,
                lang="en",
                show_log=False,
                use_gpu=False,
            )
        return self._ocr_instance

    def ocr_bytes(self, image_bytes: bytes) -> str:
        import numpy as np
        from PIL import Image

        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        arr = np.array(img)
        result = self._get_ocr().ocr(arr, cls=True)
        if not result:
            return ""
        lines: list[str] = []
        for page_result in result:
            if not page_result:
                continue
            for item in page_result:
                if item and len(item) >= 2:
                    lines.append(str(item[1][0]))
        return "\n".join(lines)


# ── Tesseract engine ───────────────────────────────────────────────────────────

class _TesseractEngine:
    """Wraps pytesseract. Requires Tesseract binary on PATH or TESSERACT_CMD."""

    def __init__(self) -> None:
        import pytesseract  # validate importability
        from app.services.tesseract_paths import apply_tesseract_cmd

        apply_tesseract_cmd()
        pytesseract.get_tesseract_version()  # raises if binary missing

    def ocr_bytes(self, image_bytes: bytes) -> str:
        import pytesseract
        from PIL import Image

        img = Image.open(io.BytesIO(image_bytes))
        return pytesseract.image_to_string(img) or ""


# ── No-op engine ───────────────────────────────────────────────────────────────

class _NoOpEngine:
    def ocr_bytes(self, image_bytes: bytes) -> str:  # noqa: ARG002
        return ""


# ── Factory / singleton ────────────────────────────────────────────────────────

_engine: OcrEngine | None = None
_engine_name: str = "none"


def _init_engine() -> tuple[OcrEngine, str]:
    try:
        eng = _PaddleEngine()
        log.info("OCR engine: PaddleOCR")
        return eng, "paddleocr"
    except Exception as exc:
        log.warning("PaddleOCR unavailable (%s); trying Tesseract", exc)

    try:
        eng = _TesseractEngine()
        log.info("OCR engine: Tesseract")
        return eng, "tesseract"
    except Exception as exc:
        log.warning("Tesseract unavailable (%s); OCR disabled", exc)

    log.warning("No OCR engine available — scanned pages will produce empty text")
    return _NoOpEngine(), "none"


def get_engine() -> OcrEngine:
    global _engine, _engine_name
    if _engine is None:
        _engine, _engine_name = _init_engine()
    return _engine


def engine_name() -> str:
    """Return the name of the active OCR engine (for logging / status)."""
    get_engine()  # ensure initialised
    return _engine_name


def ocr_image(image_bytes: bytes) -> str:
    """
    Run OCR on raw image bytes.
    Returns extracted text (may be empty string if OCR is unavailable or image is blank).
    """
    try:
        return get_engine().ocr_bytes(image_bytes) or ""
    except Exception as exc:
        log.error("OCR failed: %s", exc)
        return ""
