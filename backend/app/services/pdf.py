"""
PDF extraction + chunking service — Phase 3.

Pipeline
────────
1. Text extraction  : PyMuPDF → pdfplumber fallback (Phase 2)
2. Scanned detection: pages with < SCANNED_THRESHOLD chars trigger page-render → OCR
3. Figure extraction:
     Approach 1 — embedded raster images (bitmaps stored inside the PDF)
     Approach 2 — page-render crop (catches vector-drawn graphs/curves)
4. Chunking         : rule-based (headings + 500-token budget), preserves chunk_type

Chunk types
───────────
  "text"   — native PDF text layer
  "ocr"    — scanned / text-poor page, converted via OCR
  "figure" — extracted figure (bitmap or page-render crop), OCR'd
"""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

MAX_TOKENS = 500           # words per text/ocr chunk
HEADING_MAX_WORDS = 12
SCANNED_THRESHOLD = 150    # printable chars; below → page treated as scanned
MIN_FIGURE_PIXELS = 150    # ignore images smaller than 150×150 px (filters tiny icons/logos)
RENDER_DPI = 200           # DPI used when rendering a page for fallback
SURYA_MIN_CONFIDENCE = 0.45  # minimum Surya confidence to accept a region
SURYA_FIGURE_LABELS = {"Figure", "Picture", "Table"}  # layout labels to extract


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


# ── Figure extraction ──────────────────────────────────────────────────────────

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

    predictor = _get_surya_predictor()
    if predictor is None:
        log.warning("Surya unavailable — falling back to bitmap-only extraction")
        return _extract_figures_bitmap_fallback(file_path, pages)

    figures: list[FigureData] = []
    global_idx = 0

    scale = RENDER_DPI / 72.0
    matrix = fitz.Matrix(scale, scale)

    with fitz.open(str(file_path)) as doc:
        # Render all pages to PIL Images for batch prediction
        page_images: list[Image.Image] = []
        page_numbers: list[int] = []

        for rp in pages:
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

        # Run Surya layout detection in batch
        log.info("Running Surya layout detection on %d pages…", len(page_images))
        try:
            results = predictor(page_images)
        except Exception as exc:
            log.error("Surya layout prediction failed: %s", exc)
            return _extract_figures_bitmap_fallback(file_path, pages)

        # Process results
        for page_idx, layout_result in enumerate(results):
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
                ext: str = base_image.get("ext", "png")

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
    Primary figure extraction using Surya layout detection.
    Falls back to bitmap-only extraction if Surya is unavailable.
    """
    return _extract_figures_surya(file_path, pages)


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
