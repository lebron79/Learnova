"""
Documents router — Phase 4: Upload, Parse, OCR, Figures & Embeddings
"""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_active_user
from app.database import get_db
from app.models.user import User
from app.models.document import Document
from app.models.repository import Repository
from app.schemas.document import DocumentOut, DocumentDetail, IngestionResult
from app.services.document_ingestion import ingest_document

router = APIRouter(prefix="/documents", tags=["Documents"])

# Store uploads relative to the project root /data/ directory
_DATA_DIR = Path(__file__).resolve().parents[3] / "data"
_DATA_DIR.mkdir(parents=True, exist_ok=True)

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
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    repository_id: uuid.UUID | None = Form(None),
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

    repo = None
    if repository_id is not None:
        repo = (
            await db.execute(
                select(Repository).where(
                    Repository.id == repository_id,
                    Repository.user_id == current_user.id,
                )
            )
        ).scalar_one_or_none()
        if repo is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")

    # ── Persist to disk ────────────────────────────────────────────────────────
    safe_name = _safe_filename(file.filename or "upload.pdf")
    file_path = _DATA_DIR / safe_name
    file_path.write_bytes(content)

    # ── Create Document row (status = processing) ──────────────────────────────
    doc = Document(
        user_id=current_user.id,
        repository_id=repository_id,
        filename=safe_name,
        original_filename=file.filename or "upload.pdf",
        file_path=str(file_path),
        file_size=len(content),
        status="processing",
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    if repo is not None:
        doc.repository = repo

    background_tasks.add_task(ingest_document, doc.id)

    return IngestionResult(
        document=DocumentOut.model_validate(doc),
        chunk_count=0,
        page_count=0,
        ocr_page_count=0,
        figure_count=0,
        embedded_count=0,
        message=(
            f"Upload received for '{doc.original_filename}'. "
            "Processing started in background; status will update automatically."
        ),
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
        .options(selectinload(Document.repository))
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
        .options(selectinload(Document.chunks), selectinload(Document.repository))
    )
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return DocumentDetail.model_validate(doc)


@router.patch(
    "/{document_id}/repository",
    response_model=DocumentOut,
    summary="Move a document to a repository",
)
async def move_document_repository(
    document_id: uuid.UUID,
    repository_id: uuid.UUID | None = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> DocumentOut:
    doc = (
        await db.execute(
            select(Document).where(Document.id == document_id, Document.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    if repository_id is not None:
        repo = (
            await db.execute(
                select(Repository).where(
                    Repository.id == repository_id,
                    Repository.user_id == current_user.id,
                )
            )
        ).scalar_one_or_none()
        if repo is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")

    doc.repository_id = repository_id
    if repository_id is None:
        doc.repository = None
    else:
        doc.repository = repo
    await db.commit()
    await db.refresh(doc)
    return DocumentOut.model_validate(doc)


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
