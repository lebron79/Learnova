"""
Embedding service — Phase 4.

Model : intfloat/multilingual-e5-base  (768-dim, multilingual)
Prefix: "passage: {text}" for documents, "query: {text}" for queries  ← E5 convention

The SentenceTransformer model is lazily initialised on first use.
Heavy CPU inference is offloaded to a thread pool so async routes stay responsive.
"""

from __future__ import annotations

import asyncio
import logging
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger(__name__)

# Single shared thread pool for all CPU-bound model inference
_EXECUTOR = ThreadPoolExecutor(max_workers=2)


# ── Lazy model singleton ───────────────────────────────────────────────────────

@lru_cache(maxsize=1)
def _get_model():
    from sentence_transformers import SentenceTransformer
    from app.config import settings

    log.info("Loading embedding model '%s' (first load may take a while)…", settings.EMBEDDING_MODEL)
    model = SentenceTransformer(settings.EMBEDDING_MODEL)
    log.info("Embedding model loaded — dim=%d", settings.EMBEDDING_DIM)
    return model


# ── Synchronous helpers (run in thread pool) ──────────────────────────────────

def _encode_texts(texts: list[str], is_query: bool = False) -> list[list[float]]:
    """
    Encode a batch of texts.
    E5 models expect a "query: " / "passage: " prefix.
    Returns list of float32 vectors.
    """
    model = _get_model()
    prefix = "query: " if is_query else "passage: "
    prefixed = [prefix + t for t in texts]
    vecs = model.encode(
        prefixed,
        batch_size=32,
        normalize_embeddings=True,   # cosine similarity via dot product
        show_progress_bar=False,
    )
    return [v.tolist() for v in vecs]


# ── Async public API ───────────────────────────────────────────────────────────

async def embed_passages(texts: list[str]) -> list[list[float]]:
    """Embed document passages (non-blocking)."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(_EXECUTOR, _encode_texts, texts, False)


async def embed_query(text: str) -> list[float]:
    """Embed a single search query (non-blocking)."""
    loop = asyncio.get_event_loop()
    results = await loop.run_in_executor(_EXECUTOR, _encode_texts, [text], True)
    return results[0]
