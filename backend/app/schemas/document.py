import uuid
from datetime import datetime
from pydantic import BaseModel


# ── Chunk schemas ──────────────────────────────────────────────────────────────

class ChunkOut(BaseModel):
    id: uuid.UUID
    chunk_index: int
    content: str
    page_start: int
    page_end: int
    token_count: int
    heading: str | None
    chunk_type: str

    model_config = {"from_attributes": True}


# ── Figure schemas ─────────────────────────────────────────────────────────────

class FigureOut(BaseModel):
    id: uuid.UUID
    page_number: int
    figure_index: int
    image_path: str
    width: int
    height: int
    ocr_text: str | None

    model_config = {"from_attributes": True}


# ── Document schemas ───────────────────────────────────────────────────────────

class DocumentOut(BaseModel):
    id: uuid.UUID
    repository_id: uuid.UUID | None
    repository_name: str | None = None
    filename: str
    original_filename: str
    file_size: int
    page_count: int
    status: str
    error_message: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DocumentDetail(DocumentOut):
    chunks: list[ChunkOut] = []


class IngestionResult(BaseModel):
    document: DocumentOut
    chunk_count: int
    page_count: int
    ocr_page_count: int
    figure_count: int
    embedded_count: int
    message: str
