# =============================================================================
#  document_ingestion.py — Full pipeline orchestrator (Phase 2-4)
#
#  WHAT IT DOES:
#  This is the "glue" function that runs in the background after a PDF upload.
#  It calls pdf.py to process the file, then saves everything to the database.
#
#  PIPELINE (called via FastAPI BackgroundTasks):
#    1. Set document status → "processing"
#    2. Call process_pdf() from pdf.py:
#         - Extract text (PyMuPDF / pdfplumber)
#         - OCR scanned pages
#         - Extract figures (Surya + bitmap fallback)
#         - Build text chunks (500-word budget, heading-aware)
#    3. Delete any old chunks/figures for this document (re-ingestion support)
#    4. Save all chunks to DB (documents.chunks table)
#    5. Embed all chunk texts → 768-dim vectors (multilingual-e5-base)
#         - If embedding fails, chunks are saved without vectors
#           (search won't work but everything else will)
#    6. Save figure images to disk (/data/figures/{document_id}/)
#    7. Save figure metadata to DB (documents.figures table)
#    8. Set document status → "ready"
#    9. If any step fails → set status → "error" + store error message
#
#  CALLED FROM:
#    backend/app/routers/documents.py → POST /documents/upload endpoint
#    (runs as a background task so the upload response returns immediately)
# =============================================================================

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from sqlalchemy import delete, select

from app.database import AsyncSessionLocal
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.figure import Figure
from app.services.embedding import embed_passages   # E5 embedding model
from app.services.pdf import process_pdf            # PDF extraction + chunking

log = logging.getLogger(__name__)

# Figures are saved to /data/figures/{document_id}/{figure_index}.png
_DATA_DIR = Path(__file__).resolve().parents[3] / "data"
_FIGURES_DIR = _DATA_DIR / "figures"
_FIGURES_DIR.mkdir(parents=True, exist_ok=True)


async def ingest_document(document_id: uuid.UUID) -> None:
    """
    Full ingestion pipeline for one document.
    Runs as a background task — the HTTP response has already been returned
    by the time this function runs.

    On success: document.status = "ready"
    On failure: document.status = "error", document.error_message = <exception>
    """
    async with AsyncSessionLocal() as db:
        # Step 1: Load the document record from the database
        doc = (
            await db.execute(select(Document).where(Document.id == document_id))
        ).scalar_one_or_none()
        if doc is None:
            log.warning("Ingestion skipped; document %s not found.", document_id)
            return

        # Step 2: Mark as "processing" so the frontend can show a spinner
        doc.status = "processing"
        doc.error_message = None
        await db.flush()   # Write status to DB immediately (without full commit)

        try:
            # Step 3: Run the full PDF pipeline (text + OCR + figures + chunks)
            # process_pdf() is defined in pdf.py and returns a ProcessedPDF dataclass
            result = process_pdf(Path(doc.file_path))

            # Step 4: Clear old data (supports re-ingestion if called again)
            await db.execute(delete(Chunk).where(Chunk.document_id == document_id))
            await db.execute(delete(Figure).where(Figure.document_id == document_id))
            await db.flush()

            # Step 5: Update document metadata
            doc.page_count = len(result.pages)
            doc.status = "ready"

            # Step 6: Create Chunk ORM objects from TextChunk dataclasses
            # Each chunk stores: content, page range, token count, heading, chunk_type
            chunk_rows = [
                Chunk(
                    document_id=doc.id,
                    chunk_index=tc.chunk_index,
                    content=tc.content,
                    page_start=tc.page_start,
                    page_end=tc.page_end,
                    token_count=tc.token_count,
                    heading=tc.heading,
                    chunk_type=tc.chunk_type,   # "text" | "ocr" | "figure"
                )
                for tc in result.chunks
            ]
            db.add_all(chunk_rows)

            # Step 7: Embed all chunk texts with multilingual-e5-base
            # embed_passages() returns a list of 768-dim float vectors.
            # We store them in the Chunk.embedding column (PostgreSQL ARRAY(Float)).
            # If embedding fails (model not loaded), chunks are saved without vectors.
            contents = [c.content for c in chunk_rows]
            try:
                vectors = await embed_passages(contents)
                for chunk, vec in zip(chunk_rows, vectors):
                    chunk.embedding = vec
            except Exception as emb_exc:  # noqa: BLE001
                log.warning(
                    "Embedding failed for document %s (search unavailable): %s",
                    document_id,
                    emb_exc,
                )

            # Step 8: Save figure image files to disk
            # Figures are stored as PNG files at: /data/figures/{doc_id}/{index}.png
            doc_figures_dir = _FIGURES_DIR / str(doc.id)
            doc_figures_dir.mkdir(parents=True, exist_ok=True)

            figure_rows = []
            for fig in result.figures:
                img_filename = f"{fig.figure_index}.{fig.ext}"
                img_path = doc_figures_dir / img_filename
                try:
                    img_path.write_bytes(fig.image_bytes)   # Save PNG to disk
                    fig.image_path = str(img_path)
                except OSError:
                    fig.image_path = ""   # Save metadata even if file write fails

                # Step 9: Create Figure ORM object with metadata
                figure_rows.append(
                    Figure(
                        document_id=doc.id,
                        page_number=fig.page_number,
                        figure_index=fig.figure_index,
                        image_path=fig.image_path,
                        width=fig.width,
                        height=fig.height,
                        ocr_text=fig.ocr_text or None,   # OCR text from the figure
                    )
                )
            db.add_all(figure_rows)

            # Step 10: Commit everything to PostgreSQL in one transaction
            log.info(
                "Document %s ready: %d pages, %d chunks, %d figures (%d ocr pages)",
                document_id,
                doc.page_count,
                len(chunk_rows),
                len(figure_rows),
                result.ocr_page_count,
            )
            await db.commit()

        except Exception as exc:  # noqa: BLE001
            # If anything failed, mark the document as errored
            doc.status = "error"
            doc.error_message = str(exc)
            await db.commit()
            raise   # Re-raise so the error appears in server logs
