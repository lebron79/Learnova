"""
Documents router — Phase 4: Upload, Parse, OCR, Figures & Embeddings
"""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_active_user
from app.database import get_db
from app.models.user import User
from app.models.document import Document
from app.models.chunk import Chunk
from app.models.figure import Figure
from app.schemas.document import DocumentOut, DocumentDetail, IngestionResult
from app.services.pdf import process_pdf
from app.services.embedding import embed_passages

router = APIRouter(prefix="/documents", tags=["Documents"])

# Store uploads relative to the project root /data/ directory
_DATA_DIR = Path(__file__).resolve().parents[3] / "data"
_DATA_DIR.mkdir(parents=True, exist_ok=True)

_FIGURES_DIR = _DATA_DIR / "figures"
_FIGURES_DIR.mkdir(parents=True, exist_ok=True)

_MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB


# ── Helpers ────────────────────────────────────────────────────────────────────

def _safe_filename(original: str) -> str:
    """Return a UUID-based filename preserving the .pdf extension."""
    return f"{uuid.uuid4()}.pdf"


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.post(
    "/upload",
    response_model=IngestionResult,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and parse a PDF document",
)
async def upload_pdf(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> IngestionResult:
    # ── Validate content type ──────────────────────────────────────────────────
    if file.content_type not in ("application/pdf", "application/octet-stream"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF files are accepted.",
        )

    content = await file.read()

    if len(content) > _MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File exceeds the 50 MB limit.",
        )

    # ── Persist to disk ────────────────────────────────────────────────────────
    safe_name = _safe_filename(file.filename or "upload.pdf")
    file_path = _DATA_DIR / safe_name
    file_path.write_bytes(content)

    # ── Create Document row (status = processing) ──────────────────────────────
    doc = Document(
        user_id=current_user.id,
        filename=safe_name,
        original_filename=file.filename or "upload.pdf",
        file_path=str(file_path),
        file_size=len(content),
        status="processing",
    )
    db.add(doc)
    await db.flush()  # get doc.id without committing

    # ── Extract & chunk (OCR + figures) ───────────────────────────────────────
    try:
        result = process_pdf(file_path)

        doc.page_count = len(result.pages)
        doc.status = "ready"

        # persist chunks
        chunk_rows = [
            Chunk(
                document_id=doc.id,
                chunk_index=tc.chunk_index,
                content=tc.content,
                page_start=tc.page_start,
                page_end=tc.page_end,
                token_count=tc.token_count,
                heading=tc.heading,
                chunk_type=tc.chunk_type,
            )
            for tc in result.chunks
        ]
        db.add_all(chunk_rows)

        # ── Embed all chunks (Phase 4) ─────────────────────────────────────────
        contents = [c.content for c in chunk_rows]
        try:
            vectors = await embed_passages(contents)
            for chunk, vec in zip(chunk_rows, vectors):
                chunk.embedding = vec
            embedded_count = len(vectors)
        except Exception as emb_exc:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning(
                "Embedding failed (search will be unavailable for this doc): %s", emb_exc
            )
            embedded_count = 0

        # save figure images + persist Figure rows
        doc_figures_dir = _FIGURES_DIR / str(doc.id)
        doc_figures_dir.mkdir(parents=True, exist_ok=True)

        figure_rows = []
        for fig in result.figures:
            img_filename = f"{fig.figure_index}.{fig.ext}"
            img_path = doc_figures_dir / img_filename
            try:
                img_path.write_bytes(fig.image_bytes)
                fig.image_path = str(img_path)
            except OSError:
                fig.image_path = ""
            figure_rows.append(
                Figure(
                    document_id=doc.id,
                    page_number=fig.page_number,
                    figure_index=fig.figure_index,
                    image_path=fig.image_path,
                    width=fig.width,
                    height=fig.height,
                    ocr_text=fig.ocr_text or None,
                )
            )
        db.add_all(figure_rows)

    except Exception as exc:  # noqa: BLE001
        doc.status = "error"
        doc.error_message = str(exc)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"PDF processing failed: {exc}",
        ) from exc

    await db.commit()
    await db.refresh(doc)

    parts = [f"'{doc.original_filename}'"]
    parts.append(f"{len(chunk_rows)} chunks across {doc.page_count} pages")
    if result.ocr_page_count:
        parts.append(f"{result.ocr_page_count} OCR page(s)")
    if result.figure_count:
        parts.append(f"{result.figure_count} figure(s) extracted")
    if embedded_count:
        parts.append(f"{embedded_count} chunks embedded")

    return IngestionResult(
        document=DocumentOut.model_validate(doc),
        chunk_count=len(chunk_rows),
        page_count=doc.page_count,
        ocr_page_count=result.ocr_page_count,
        figure_count=result.figure_count,
        embedded_count=embedded_count,
        message="Successfully ingested " + " — ".join(parts) + ".",
    )


@router.get(
    "/",
    response_model=list[DocumentOut],
    summary="List all documents for the current user",
)
async def list_documents(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> list[DocumentOut]:
    result = await db.execute(
        select(Document)
        .where(Document.user_id == current_user.id)
        .order_by(Document.created_at.desc())
    )
    docs = result.scalars().all()
    return [DocumentOut.model_validate(d) for d in docs]


@router.get(
    "/{document_id}",
    response_model=DocumentDetail,
    summary="Get a single document with its chunks",
)
async def get_document(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> DocumentDetail:
    result = await db.execute(
        select(Document)
        .where(Document.id == document_id, Document.user_id == current_user.id)
        .options(selectinload(Document.chunks))
    )
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return DocumentDetail.model_validate(doc)


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Delete a document and all linked data",
)
async def delete_document(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Response:
    result = await db.execute(
        select(Document).where(Document.id == document_id, Document.user_id == current_user.id)
    )
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    # Remove PDF file from disk
    try:
        Path(doc.file_path).unlink(missing_ok=True)
    except OSError:
        pass

    # Remove figure image files from disk
    from app.models.figure import Figure as FigureModel
    figures = (await db.execute(
        select(FigureModel).where(FigureModel.document_id == document_id)
    )).scalars().all()
    for fig in figures:
        try:
            Path(fig.image_path).unlink(missing_ok=True)
        except OSError:
            pass
    # Remove the document figure directory too
    import shutil
    fig_dir = Path("data/figures") / str(document_id)
    if fig_dir.exists():
        try:
            shutil.rmtree(fig_dir, ignore_errors=True)
        except OSError:
            pass

    # Delete document — ORM cascades will remove all linked rows
    # (chunks, concepts, figures, summaries, flashcards, questions, exams)
    await db.delete(doc)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ── GET /documents/figures/{figure_id} — Serve figure image ────────────────────

@router.get(
    "/figures/{figure_id}",
    summary="Serve an extracted figure image (authenticated)",
)
async def get_figure_image(
    figure_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Response:
    """Return the raw image bytes for a figure extracted from a user-owned document."""
    from app.models.figure import Figure as FigureModel  # local import to avoid circular

    # Fetch figure and verify ownership via document join
    stmt = (
        select(FigureModel)
        .join(Document, FigureModel.document_id == Document.id)
        .where(FigureModel.id == figure_id, Document.user_id == current_user.id)
    )
    fig = (await db.execute(stmt)).scalar_one_or_none()
    if fig is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Figure not found.")

    img_path = Path(fig.image_path)
    if not img_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Figure image file not found on disk.",
        )

    suffix = img_path.suffix.lower().lstrip(".")
    media_type = {
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "gif": "image/gif",
        "webp": "image/webp",
    }.get(suffix, "image/png")

    return Response(content=img_path.read_bytes(), media_type=media_type)
