"""
Search router — Phase 4: Semantic vector search (RAG retrieval)

Backend : Python-side cosine similarity using numpy
          (embeddings stored as float8[] in PostgreSQL)
          Drop-in compatible with pgvector on production (just change column type)

Flow
────
1. Embed the user's query with multilingual-e5-base ("query: " prefix)
2. Load all embedded chunks for the user's documents from PostgreSQL
3. Compute cosine similarity via numpy dot product (embeddings are unit-normalised)
4. (Optional) Cross-encoder rerank top candidates
5. Return top-k results with page references and similarity scores
"""

from __future__ import annotations

import uuid

import numpy as np
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.deps import get_current_active_user
from app.database import get_db
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.user import User
from app.schemas.search import SearchQuery, SearchResponse, SearchResultItem
from app.services.embedding import embed_query

router = APIRouter(prefix="/search", tags=["Search"])


# ── Helpers ────────────────────────────────────────────────────────────────────

def _cosine_scores(
    query_vec: list[float],
    chunk_vecs: list[list[float]],
) -> np.ndarray:
    """
    Batched cosine similarity.
    Because both query and passages are L2-normalised (normalize_embeddings=True),
    cosine_similarity(a, b) == dot(a, b).
    Returns shape (N,) float32.
    """
    q = np.array(query_vec, dtype=np.float32)
    M = np.array(chunk_vecs, dtype=np.float32)
    scores = M @ q   # (N,)
    return scores


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.post(
    "/",
    response_model=SearchResponse,
    summary="Semantic search over your documents",
)
async def search(
    body: SearchQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> SearchResponse:
    # ── 1. Embed query ─────────────────────────────────────────────────────────
    query_vec = await embed_query(body.query)

    # ── 2. Load candidate chunks from DB ──────────────────────────────────────
    stmt = (
        select(Chunk, Document.original_filename)
        .join(Document, Chunk.document_id == Document.id)
        .where(Document.user_id == current_user.id)
        .where(Chunk.embedding.is_not(None))
    )

    if body.document_ids:
        stmt = stmt.where(Chunk.document_id.in_(body.document_ids))

    rows = (await db.execute(stmt)).all()

    if not rows:
        return SearchResponse(query=body.query, total=0, results=[])

    # ── 3. Cosine similarity (numpy) ───────────────────────────────────────────
    chunk_list = [row.Chunk for row in rows]
    filenames  = [row.original_filename for row in rows]
    vecs       = [c.embedding for c in chunk_list]

    scores = _cosine_scores(query_vec, vecs)   # shape (N,)

    top_k = min(body.top_k, settings.SEARCH_TOP_K)
    # Partial argsort — get indices of top-k highest scores
    if len(scores) <= top_k:
        top_indices = np.argsort(scores)[::-1]
    else:
        top_indices = np.argpartition(scores, -top_k)[-top_k:]
        top_indices = top_indices[np.argsort(scores[top_indices])[::-1]]

    items = [
        SearchResultItem(
            chunk_id=chunk_list[i].id,
            document_id=chunk_list[i].document_id,
            original_filename=filenames[i],
            content=chunk_list[i].content,
            page_start=chunk_list[i].page_start,
            page_end=chunk_list[i].page_end,
            heading=chunk_list[i].heading,
            chunk_type=chunk_list[i].chunk_type,
            score=round(float(scores[i]), 4),
        )
        for i in top_indices
    ]

    # ── 4. Optional reranking ──────────────────────────────────────────────────
    if body.rerank and settings.RERANKER_ENABLED:
        from app.services.reranker import rerank

        passages = [it.content for it in items]
        rerank_scores = await rerank(body.query, passages)
        ranked = sorted(
            zip(rerank_scores, items), key=lambda x: x[0], reverse=True
        )
        items = []
        for new_score, item in ranked[: settings.SEARCH_RERANK_TOP_N]:
            item.score = round(float(new_score), 4)
            items.append(item)

    return SearchResponse(query=body.query, total=len(items), results=items)


@router.get(
    "/status",
    summary="Embedding coverage for the current user's documents",
)
async def embedding_status(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Returns total chunks and how many have been embedded."""
    doc_result = await db.execute(
        select(Document.id).where(Document.user_id == current_user.id)
    )
    doc_ids = [row[0] for row in doc_result.all()]

    if not doc_ids:
        return {"total_chunks": 0, "embedded_chunks": 0, "coverage_pct": 0.0}

    total_result = await db.execute(
        select(Chunk.id).where(Chunk.document_id.in_(doc_ids))
    )
    total = len(total_result.all())

    embedded_result = await db.execute(
        select(Chunk.id)
        .where(Chunk.document_id.in_(doc_ids))
        .where(Chunk.embedding.is_not(None))
    )
    embedded = len(embedded_result.all())

    return {
        "total_chunks": total,
        "embedded_chunks": embedded,
        "coverage_pct": round(embedded / total * 100, 1) if total else 0.0,
    }
