import uuid
from pydantic import BaseModel, Field


# ── Search request ─────────────────────────────────────────────────────────────

class SearchQuery(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000, description="Natural-language search query")
    top_k: int = Field(default=5, ge=1, le=50, description="Number of results to return")
    document_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Restrict search to these document IDs (omit for all user documents)",
    )
    rerank: bool = Field(default=False, description="Apply cross-encoder reranking (slower but more accurate)")


# ── Search response ────────────────────────────────────────────────────────────

class SearchResultItem(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    original_filename: str
    content: str
    page_start: int
    page_end: int
    heading: str | None
    chunk_type: str
    score: float = Field(description="Cosine similarity 0-1 (higher = more relevant)")

    model_config = {"from_attributes": True}


class SearchResponse(BaseModel):
    query: str
    total: int
    results: list[SearchResultItem]
