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
