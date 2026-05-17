"""
Optional cross-encoder reranker — Phase 4.

Model : BAAI/bge-reranker-base
Enable by setting RERANKER_ENABLED=true in .env

Takes the top-k vector hits and reranks them using a cross-encoder for
higher-quality final ordering before returning results to the client.
"""

from __future__ import annotations

import asyncio
import logging
import math
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger(__name__)

_EXECUTOR = ThreadPoolExecutor(max_workers=1)


@lru_cache(maxsize=1)
def _get_reranker():
    from sentence_transformers import CrossEncoder
    from app.config import settings

    log.info("Loading reranker model '%s'…", settings.RERANKER_MODEL)
    reranker = CrossEncoder(settings.RERANKER_MODEL)
    log.info("Reranker model loaded")
    return reranker


def _rerank_sync(query: str, passages: list[str]) -> list[float]:
    """Return a relevance score for each (query, passage) pair."""
    reranker = _get_reranker()
    pairs = [[query, p] for p in passages]
    scores = reranker.predict(pairs, show_progress_bar=False)
    return [float(s) for s in scores]


async def rerank(query: str, passages: list[str]) -> list[float]:
    """Async wrapper — returns parallel relevance scores for each passage."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(_EXECUTOR, _rerank_sync, query, passages)


def normalize_reranker_score(raw: float) -> float:
    """Map cross-encoder logit to (0, 1) for blending with cosine similarity."""
    if raw >= 20:
        return 1.0
    if raw <= -20:
        return 0.0
    return 1.0 / (1.0 + math.exp(-raw))


def grading_query(stem: str, reference: str) -> str:
    """Build the query side of a (query, student_answer) grading pair."""
    stem_part = stem.strip()[:500]
    ref_part = reference.strip()[:500]
    if stem_part:
        return f"{stem_part}\nExpected answer: {ref_part}"
    return f"Expected answer: {ref_part}"


async def score_student_vs_references(
    stem: str,
    student_answer: str,
    references: list[str],
) -> tuple[float, list[float]]:
    """
    Cross-encoder relevance of student_answer to each reference (with question stem).
    Returns (best normalized score in [0,1], per-reference normalized scores).
    """
    if not student_answer.strip() or not references:
        return 0.0, []

    try:
        queries = [grading_query(stem, ref) for ref in references]
        passages = [student_answer.strip()] * len(references)
        raw_scores = await _score_pairs(queries, passages)
    except Exception as exc:
        log.warning("Cross-encoder grading failed, falling back to cosine only: %s", exc)
        return 0.0, []

    norm = [normalize_reranker_score(s) for s in raw_scores]
    return (max(norm) if norm else 0.0), norm


async def score_query_passage_pairs(queries: list[str], passages: list[str]) -> list[float]:
    """Score multiple (query, passage) pairs in one executor call."""
    if not queries:
        return []
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        _EXECUTOR,
        _rerank_multi_sync,
        queries,
        passages,
    )


async def _score_pairs(queries: list[str], passages: list[str]) -> list[float]:
    """Backward-compatible alias."""
    return await score_query_passage_pairs(queries, passages)


def _rerank_multi_sync(queries: list[str], passages: list[str]) -> list[float]:
    reranker = _get_reranker()
    pairs = [[q, p] for q, p in zip(queries, passages)]
    scores = reranker.predict(pairs, show_progress_bar=False)
    return [float(s) for s in scores]
