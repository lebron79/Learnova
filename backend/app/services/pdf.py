# =============================================================================
#  pdf.py — PDF extraction, OCR, figure detection, and chunking (Phase 3)
#
#  WHAT IT DOES:
#  This is the core document processing service. Given a PDF file path,
#  it returns a ProcessedPDF object containing all text chunks and figures.
#
#  PIPELINE (called by process_pdf()):
#  1. TEXT EXTRACTION:
#       Primary: PyMuPDF (fitz) — fast, accurate for digital PDFs
#       Fallback: pdfplumber   — used if PyMuPDF returns 0 text (encrypted/unusual)
#
#  2. SCANNED PAGE DETECTION:
#       If a page has fewer than SCANNED_THRESHOLD (150) printable characters,
#       it's likely a scanned image. The page is rendered at 2x resolution
#       and passed to OCR (Tesseract or EasyOCR via ocr.py).
#
#  3. FIGURE EXTRACTION:
#       Strategy A (Surya deep learning model):
#         - Renders each page at 200 DPI as a PIL Image
#         - Surya's LayoutPredictor identifies regions: Figure, Table, Picture
#         - Regions above confidence threshold (0.45) are cropped and OCR'd
#       Strategy B (bitmap fallback):
#         - Extracts xref-embedded raster images directly from the PDF binary
#         - Used when Surya is unavailable or finds fewer than 2 figures
#       Merging: if both strategies run, results are deduplicated by (page, size)
#
#  4. CHUNKING:
#       Text and OCR pages → _build_text_chunks():
#         - Splits on heading lines (Chapter X, # Header, ALL-CAPS, 1.2.3 format)
#         - Each chunk is max MAX_TOKENS (500) words
#         - Preserves which heading section each chunk belongs to
#       Figures → _build_figure_chunks():
#         - One chunk per figure containing its OCR text
#         - Skipped if OCR text is blank
#
#  CHUNK TYPES:
#    "text"   — normal text from a digital PDF page
#    "ocr"    — text recovered from a scanned/image page via OCR
#    "figure" — text extracted from a figure/diagram region via OCR
#
#  CALLED FROM:
#    backend/app/services/document_ingestion.py → ingest_document()
# =============================================================================

from __future__ import annotations

import io
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from dataclasses import dataclass
from pathlib import Path

from app.config import settings

# Surya uses tqdm; on Windows CPU ingest looks "stuck" at 0% for minutes with no server logs.
os.environ.setdefault("TQDM_DISABLE", "1")

log = logging.getLogger(__name__)

# ── Tunable constants ─────────────────────────────────────────────────────────

MAX_TOKENS = 500           # Max words per text chunk (500 ≈ one paragraph)
HEADING_MAX_WORDS = 12     # Headings must be short — reject lines > 12 words
SCANNED_THRESHOLD = 150    # Pages with <150 printable chars → treated as scanned → OCR
MIN_FIGURE_PIXELS = 150    # Reject figures smaller than 150x150px (filters icons/noise)
RENDER_DPI = 200           # DPI for rendering pages to images (higher = more detail)
SURYA_MIN_CONFIDENCE = 0.45  # Surya confidence must be >= 45% to accept a region
SURYA_FIGURE_LABELS = {"Figure", "Picture", "Table"}  # Which Surya labels to extract
MAX_BLACK_PIXEL_RATIO = 0.96  # Reject images that are >96% black (black rectangles/noise)
MIN_FIGURES_TARGET = 2        # If Surya finds <2 figures, also run bitmap fallback


# ── Data containers ────────────────────────────────────────────────────────────

@dataclass
class RawPage:
    page_number: int   # 1-based
    text: str
    is_scanned: bool = False


@dataclass
class TextChunk:
    chunk_index: int
    content: str
    page_start: int
    page_end: int
    token_count: int
    heading: str | None = None
    chunk_type: str = "text"   # text | ocr | figure


@dataclass
class FigureData:
    page_number: int
    figure_index: int
    image_bytes: bytes
    ext: str
    width: int
    height: int
    ocr_text: str = ""
    image_path: str = ""       # filled in by the router after saving to disk


@dataclass
class ProcessedPDF:
    pages: list[RawPage]
    chunks: list[TextChunk]
    figures: list[FigureData]
    ocr_page_count: int
    figure_count: int


# ── Text extraction ────────────────────────────────────────────────────────────

def _extract_text_pymupdf(file_path: Path) -> list[RawPage]:
    import fitz

    pages: list[RawPage] = []
    with fitz.open(str(file_path)) as doc:
        for i, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            pages.append(RawPage(page_number=i, text=text))
    return pages


def _extract_text_pdfplumber(file_path: Path) -> list[RawPage]:
    import pdfplumber

    pages: list[RawPage] = []
    with pdfplumber.open(str(file_path)) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            pages.append(RawPage(page_number=i, text=text))
    return pages


def _extract_text(file_path: Path) -> list[RawPage]:
    """Try PyMuPDF first; fall back to pdfplumber."""
    try:
        pages = _extract_text_pymupdf(file_path)
        non_empty = sum(1 for p in pages if p.text.strip())
        if non_empty == 0 and pages:
            raise ValueError("PyMuPDF returned no text")
        return pages
    except Exception:
        return _extract_text_pdfplumber(file_path)


# ── Scanned-page OCR ───────────────────────────────────────────────────────────

def _render_page_png(file_path: Path, page_number: int) -> bytes:
    """Render a single PDF page to PNG bytes at 2× resolution."""
    import fitz

    with fitz.open(str(file_path)) as doc:
        page = doc[page_number - 1]
        mat = fitz.Matrix(2.0, 2.0)
        pix = page.get_pixmap(matrix=mat)
        return pix.tobytes("png")


def _ocr_scanned_pages(file_path: Path, pages: list[RawPage]) -> list[RawPage]:
    """
    For pages where native text is sparse, render to image and OCR.
    Returns updated page list.
    """
    from app.services.ocr import ocr_image

    updated: list[RawPage] = []
    for rp in pages:
        printable = len([c for c in rp.text if not c.isspace()])
        if printable < SCANNED_THRESHOLD:
            log.info("Page %d appears scanned — running OCR", rp.page_number)
            try:
                png = _render_page_png(file_path, rp.page_number)
                ocr_text = ocr_image(png)
                updated.append(RawPage(page_number=rp.page_number, text=ocr_text, is_scanned=True))
                continue
            except Exception as exc:
                log.warning("OCR failed for page %d: %s", rp.page_number, exc)
        updated.append(rp)
    return updated


# ── Surya layout model (lazy singleton) ────────────────────────────────────────

_surya_predictor = None  # type: ignore


def _get_surya_predictor():
    """Lazy-load the Surya LayoutPredictor (downloads model on first run)."""
    global _surya_predictor
    if _surya_predictor is not None:
        return _surya_predictor
    try:
        from surya.layout import LayoutPredictor
        from surya.foundation import FoundationPredictor
        log.info("Loading Surya layout model (first call — may download weights)…")
        foundation = FoundationPredictor(device="cpu")
        _surya_predictor = LayoutPredictor(foundation)
        log.info("Surya layout model ready.")
        return _surya_predictor
    except Exception as exc:
        log.warning("Surya not available — figure extraction will use bitmap-only fallback: %s", exc)
        return None


# ── Image preprocessing ────────────────────────────────────────────────────────

def _preprocess_for_ocr(image_bytes: bytes, min_width: int = 1200) -> bytes:
    """
    Upscale images that are too small for accurate OCR and enhance contrast.
    Returns PNG bytes ready for the OCR engine.
    """
    try:
        from PIL import Image, ImageEnhance, ImageFilter
        import io as _io

        img = Image.open(_io.BytesIO(image_bytes)).convert("RGB")
        w, h = img.size

        # Upscale so the shorter dimension is at least min_width / 2
        target = min_width
        if w < target:
            scale = target / w
            new_w, new_h = int(w * scale), int(h * scale)
            img = img.resize((new_w, new_h), Image.LANCZOS)

        # Mild sharpening + contrast boost
        img = ImageEnhance.Contrast(img).enhance(1.5)
        img = ImageEnhance.Sharpness(img).enhance(1.3)

        out = _io.BytesIO()
        img.save(out, format="PNG", optimize=False)
        return out.getvalue()
    except Exception as exc:
        log.debug("Image preprocessing failed — using raw bytes: %s", exc)
        return image_bytes


def _is_mostly_black(image_bytes: bytes, threshold: int = 18) -> bool:
    """
    Heuristic filter to drop unusable crops/images that appear as black blocks.
    Returns True if the ratio of very-dark pixels is too high.
    """
    try:
        from PIL import Image
        import io as _io

        img = Image.open(_io.BytesIO(image_bytes)).convert("L")
        pixels = img.getdata()
        total = len(pixels)
        if total == 0:
            return True
        dark = sum(1 for p in pixels if p <= threshold)
        return (dark / total) >= MAX_BLACK_PIXEL_RATIO
    except Exception:
        return False


def _normalize_image_for_storage(image_bytes: bytes) -> tuple[bytes, int, int]:
    """
    Normalize extracted images so transparent/alpha images don't become black blocks
    in the UI. Returns PNG bytes + width + height.
    """
    from PIL import Image
    import io as _io

    img = Image.open(_io.BytesIO(image_bytes))
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        bg.alpha_composite(rgba)
        img = bg.convert("RGB")
    else:
        img = img.convert("RGB")

    out = _io.BytesIO()
    img.save(out, format="PNG", optimize=False)
    return out.getvalue(), img.width, img.height


# ── Figure extraction ──────────────────────────────────────────────────────────

def _surya_predict_with_timeout(predictor, images: list, timeout_sec: int):
    """Run Surya layout predict in a worker thread so we can abort hung CPU runs."""

    def _run():
        return predictor(images)

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_run)
        return future.result(timeout=timeout_sec)


def _extract_figures_surya(
    file_path: Path,
    pages: list[RawPage],
) -> list[FigureData]:
    """
    Use Surya layout detection to find figure/picture/table regions on each
    PDF page, crop them, and OCR for captions.

    Surya classifies every region on a page as one of: Text, SectionHeader,
    ListItem, Caption, Figure, Picture, Table, Equation, etc.  We only keep
    regions labelled Figure / Picture / Table.
    """
    import fitz
    from PIL import Image
    from app.services.ocr import ocr_image

    if not settings.SURYA_LAYOUT_ENABLED:
        log.info("Surya layout disabled (SURYA_LAYOUT_ENABLED=false) — bitmap extraction only")
        return []

    predictor = _get_surya_predictor()
    if predictor is None:
        log.warning("Surya unavailable — falling back to bitmap-only extraction")
        return []

    work_pages = list(pages)
    if settings.SURYA_MAX_PAGES > 0:
        work_pages = work_pages[: settings.SURYA_MAX_PAGES]
        if len(work_pages) < len(pages):
            log.info(
                "Surya capped to first %d page(s) (SURYA_MAX_PAGES); bitmap covers all pages",
                len(work_pages),
            )

    figures: list[FigureData] = []
    global_idx = 0
    batch_size = max(1, settings.SURYA_BATCH_SIZE)
    timeout_sec = max(30, settings.SURYA_PAGE_TIMEOUT_SEC)

    scale = RENDER_DPI / 72.0
    matrix = fitz.Matrix(scale, scale)

    with fitz.open(str(file_path)) as doc:
        page_images: list[Image.Image] = []
        page_numbers: list[int] = []

        for rp in work_pages:
            page = doc[rp.page_number - 1]
            try:
                pix = page.get_pixmap(matrix=matrix)
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                page_images.append(img)
                page_numbers.append(rp.page_number)
            except Exception as exc:
                log.warning("Could not render page %d: %s", rp.page_number, exc)

        if not page_images:
            return figures

        total = len(page_images)
        log.info(
            "Surya layout: %d page(s), batch_size=%d, timeout=%ds per batch (CPU may be slow)",
            total,
            batch_size,
            timeout_sec,
        )

        all_results: list = []
        for start in range(0, total, batch_size):
            end = min(start + batch_size, total)
            batch_imgs = page_images[start:end]
            batch_nums = page_numbers[start:end]
            log.info(
                "Surya layout batch %d–%d / %d (pages %s)…",
                start + 1,
                end,
                total,
                batch_nums,
            )
            try:
                batch_results = _surya_predict_with_timeout(
                    predictor, batch_imgs, timeout_sec * len(batch_imgs)
                )
                all_results.extend(batch_results)
            except FuturesTimeoutError:
                log.warning(
                    "Surya timed out on pages %s — skipping remaining Surya pages",
                    batch_nums,
                )
                break
            except Exception as exc:
                log.error("Surya layout prediction failed on pages %s: %s", batch_nums, exc)
                break

        if not all_results:
            return figures

        # Process results
        for page_idx, layout_result in enumerate(all_results):
            page_num = page_numbers[page_idx]
            page_img = page_images[page_idx]
            img_w, img_h = page_img.size

            for bbox in layout_result.bboxes:
                label = bbox.label
                confidence = bbox.confidence or 0.0

                # Only keep figure-like regions
                if label not in SURYA_FIGURE_LABELS:
                    continue
                if confidence < SURYA_MIN_CONFIDENCE:
                    log.debug("Page %d: skipping %s with low confidence %.2f",
                              page_num, label, confidence)
                    continue

                # Extract polygon bounding box (4 corners → axis-aligned rect)
                polygon = bbox.polygon  # [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
                xs = [p[0] for p in polygon]
                ys = [p[1] for p in polygon]
                x0 = max(0, int(min(xs)))
                y0 = max(0, int(min(ys)))
                x1 = min(img_w, int(max(xs)))
                y1 = min(img_h, int(max(ys)))

                crop_w = x1 - x0
                crop_h = y1 - y0
                if crop_w < MIN_FIGURE_PIXELS or crop_h < MIN_FIGURE_PIXELS:
                    continue

                # Crop the figure region
                cropped = page_img.crop((x0, y0, x1, y1))
                buf = io.BytesIO()
                cropped.save(buf, format="PNG")
                img_bytes = buf.getvalue()
                img_bytes, crop_w, crop_h = _normalize_image_for_storage(img_bytes)
                if _is_mostly_black(img_bytes):
                    log.debug("Page %d: skipping mostly-black Surya crop", page_num)
                    continue

                # OCR the cropped figure
                processed = _preprocess_for_ocr(img_bytes)
                ocr_text = ocr_image(processed)

                log.info("Page %d: found %s (%.0f%% conf) — %dx%d",
                         page_num, label, confidence * 100, crop_w, crop_h)

                figures.append(
                    FigureData(
                        page_number=page_num,
                        figure_index=global_idx,
                        image_bytes=img_bytes,
                        ext="png",
                        width=crop_w,
                        height=crop_h,
                        ocr_text=ocr_text,
                    )
                )
                global_idx += 1

    log.info("Surya figure extraction: %d figures found", len(figures))
    return figures


def _extract_figures_bitmap_fallback(
    file_path: Path,
    pages: list[RawPage],
) -> list[FigureData]:
    """
    Fallback: extract only embedded raster/bitmap images (xref objects) when
    Surya is not available.  Applies basic size filtering.
    """
    import fitz
    from app.services.ocr import ocr_image

    figures: list[FigureData] = []
    global_idx = 0

    with fitz.open(str(file_path)) as doc:
        seen_xrefs: set[int] = set()

        for rp in pages:
            page = doc[rp.page_number - 1]
            image_list = page.get_images(full=True)

            for img_info in image_list:
                xref = img_info[0]
                w, h = img_info[2], img_info[3]
                if xref in seen_xrefs:
                    continue
                if w < MIN_FIGURE_PIXELS or h < MIN_FIGURE_PIXELS:
                    continue
                try:
                    base_image = doc.extract_image(xref)
                except Exception:
                    continue
                if not base_image:
                    continue

                img_bytes: bytes = base_image["image"]
                img_bytes, w, h = _normalize_image_for_storage(img_bytes)
                ext: str = "png"
                if _is_mostly_black(img_bytes):
                    continue

                processed = _preprocess_for_ocr(img_bytes)
                ocr_text = ocr_image(processed)

                figures.append(
                    FigureData(
                        page_number=rp.page_number,
                        figure_index=global_idx,
                        image_bytes=img_bytes,
                        ext=ext,
                        width=w,
                        height=h,
                        ocr_text=ocr_text,
                    )
                )
                seen_xrefs.add(xref)
                global_idx += 1

    return figures


def _extract_figures(file_path: Path, pages: list[RawPage]) -> list[FigureData]:
    """
    Layout detection (Surya) plus embedded raster extraction (bitmap fallback).
    Both strategies always run so vector-only PDFs still pick up embedded images
    even when Surya returns a few low-quality regions.
    """
    primary = _extract_figures_surya(file_path, pages)
    backup = _extract_figures_bitmap_fallback(file_path, pages)

    if not backup:
        log.info("Figure extraction: %d from layout/embedded (no extra bitmap hits)", len(primary))
        return primary

    merged: list[FigureData] = list(primary)
    seen = {(f.page_number, f.width, f.height) for f in merged}
    for fig in backup:
        key = (fig.page_number, fig.width, fig.height)
        if key in seen:
            continue
        fig.figure_index = len(merged)
        merged.append(fig)
        seen.add(key)

    log.info(
        "Figure extraction: %d layout + %d embedded → %d merged",
        len(primary),
        len(backup),
        len(merged),
    )
    return merged


# ── Heading detection ──────────────────────────────────────────────────────────

_HEADING_RE = re.compile(
    r"^(?:"
    r"(?:chapter|section|part|appendix)\s+[\dIVXivx]+[:\s]"
    r"|[#]{1,3}\s+"
    r"|(?:\d+\.){1,3}\s+"
    r")",
    re.IGNORECASE,
)


def _is_heading(line: str) -> bool:
    line = line.strip()
    if not line:
        return False
    words = line.split()
    if len(words) > HEADING_MAX_WORDS:
        return False
    if _HEADING_RE.match(line):
        return True
    if line.isupper() and len(line) >= 3:
        return True
    return False


def _count_tokens(text: str) -> int:
    return len(text.split())


# ── Text / OCR chunking ────────────────────────────────────────────────────────

def _build_text_chunks(pages: list[RawPage]) -> list[TextChunk]:
    """Produce text/ocr chunks from page texts."""
    chunks: list[TextChunk] = []
    chunk_index = 0

    buffer_lines: list[str] = []
    buffer_tokens: int = 0
    current_heading: str | None = None
    page_start: int = 1
    current_page: int = 1
    current_type: str = "text"

    def flush(p_end: int) -> None:
        nonlocal chunk_index, buffer_lines, buffer_tokens, current_heading, page_start
        text = "\n".join(buffer_lines).strip()
        if not text:
            return
        chunks.append(
            TextChunk(
                chunk_index=chunk_index,
                content=text,
                page_start=page_start,
                page_end=p_end,
                token_count=_count_tokens(text),
                heading=current_heading,
                chunk_type=current_type,
            )
        )
        chunk_index += 1
        buffer_lines = []
        buffer_tokens = 0

    for rp in pages:
        current_page = rp.page_number
        page_type = "ocr" if rp.is_scanned else "text"

        if page_type != current_type and buffer_lines:
            flush(current_page)
            page_start = current_page

        current_type = page_type

        for line in rp.text.splitlines():
            line_tokens = _count_tokens(line)
            if _is_heading(line):
                flush(current_page)
                current_heading = line.strip()
                page_start = current_page
                buffer_lines = [line]
                buffer_tokens = line_tokens
            elif buffer_tokens + line_tokens > MAX_TOKENS:
                flush(current_page)
                page_start = current_page
                buffer_lines = [line]
                buffer_tokens = line_tokens
            else:
                if not buffer_lines:
                    page_start = current_page
                buffer_lines.append(line)
                buffer_tokens += line_tokens

    flush(current_page)
    return chunks


def _build_figure_chunks(figures: list[FigureData], start_index: int) -> list[TextChunk]:
    """Convert figure OCR results into figure-type chunks (skip blank OCR)."""
    chunks: list[TextChunk] = []
    for i, fig in enumerate(figures):
        text = fig.ocr_text.strip()
        if not text:
            continue
        chunks.append(
            TextChunk(
                chunk_index=start_index + i,
                content=text,
                page_start=fig.page_number,
                page_end=fig.page_number,
                token_count=_count_tokens(text),
                heading=f"Figure {fig.figure_index + 1} (page {fig.page_number})",
                chunk_type="figure",
            )
        )
    return chunks


# ── Public API ─────────────────────────────────────────────────────────────────

def process_pdf(file_path: str | Path) -> ProcessedPDF:
    """
    Full Phase 3 pipeline:
      1. Extract text layer
      2. OCR scanned pages
      3. Extract + OCR embedded figures
      4. Build typed chunks (text / ocr / figure)
    """
    file_path = Path(file_path)

    pages = _extract_text(file_path)
    pages = _ocr_scanned_pages(file_path, pages)
    ocr_page_count = sum(1 for p in pages if p.is_scanned)

    figures = _extract_figures(file_path, pages)

    text_chunks = _build_text_chunks(pages)
    figure_chunks = _build_figure_chunks(figures, start_index=len(text_chunks))

    all_chunks = text_chunks + figure_chunks
    for idx, c in enumerate(all_chunks):
        c.chunk_index = idx

    return ProcessedPDF(
        pages=pages,
        chunks=all_chunks,
        figures=figures,
        ocr_page_count=ocr_page_count,
        figure_count=len(figures),
    )
