# =============================================================================
#  embedding.py — Embedding service (Phase 4)
#
#  WHAT IT DOES:
#  Converts text (chunks, concept names, queries, student answers) into
#  768-dimensional float vectors using the multilingual-e5-base model.
#
#  WHY EMBEDDINGS?
#  Two texts that mean the same thing (even in different languages) produce
#  vectors that are "close" in 768-dim space. Closeness is measured using
#  cosine similarity = dot product (since all vectors are L2-normalized).
#
#  WHERE IS THIS USED?
#  - document_ingestion.py → embed all text chunks after PDF processing
#  - concept_extractor.py  → embed concept names for cosine deduplication
#  - canonical_matching.py → embed concepts to match global ML/AI topics
#  - grader.py             → embed student + correct answers for grading
#  - search router         → embed the user's search query
#
#  HOW E5 WORKS (E5 = Embeddings from bidirectional Encoder):
#  The model expects a prefix on every input:
#    "passage: {text}" → for documents and stored content (passages)
#    "query: {text}"   → for search queries and answer grading
#  This prefix tells the model whether the text is being stored or searched.
#
#  ASYNC DESIGN:
#  The embedding model is CPU-heavy. Running it on the main async thread
#  would block all other HTTP requests. Instead, we run it in a thread pool
#  (_EXECUTOR) so FastAPI stays responsive while encoding happens.
# =============================================================================

from __future__ import annotations

import asyncio
import logging
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger(__name__)

# Single shared thread pool — 2 workers handles concurrent encoding requests
# without spinning up too many threads on CPU-only hardware.
_EXECUTOR = ThreadPoolExecutor(max_workers=2)


# ── Lazy model singleton ───────────────────────────────────────────────────────
# The model is downloaded from HuggingFace on first use (~300 MB).
# @lru_cache(maxsize=1) ensures it's only loaded once per process.

@lru_cache(maxsize=1)
def _get_model():
    """
    Load the SentenceTransformer model into memory on first call.
    Subsequent calls return the cached model instantly.
    """
    from sentence_transformers import SentenceTransformer
    from app.config import settings

    log.info("Loading embedding model '%s' (first load may take a while)…", settings.EMBEDDING_MODEL)
    model = SentenceTransformer(settings.EMBEDDING_MODEL)
    log.info("Embedding model loaded — dim=%d", settings.EMBEDDING_DIM)
    return model


# ── Synchronous encoder (runs in thread pool) ─────────────────────────────────

def _encode_texts(texts: list[str], is_query: bool = False) -> list[list[float]]:
    """
    Encode a batch of texts into 768-dim L2-normalized float vectors.

    Parameters:
      texts    — list of text strings to encode
      is_query — True for search queries and answer grading;
                 False for document passages and concept names

    Why normalize=True?
      L2-normalized vectors let us compute cosine similarity using a simple
      dot product instead of the full cosine formula. This is much faster
      when comparing many vectors (e.g. searching through thousands of chunks).

    Why batch_size=32?
      Groups 32 texts into a single GPU/CPU forward pass. Larger batches
      are more efficient but use more memory.
    """
    model = _get_model()
    prefix = "query: " if is_query else "passage: "
    prefixed = [prefix + t for t in texts]
    vecs = model.encode(
        prefixed,
        batch_size=32,
        normalize_embeddings=True,   # ← makes cosine sim = dot product
        show_progress_bar=False,
    )
    return [v.tolist() for v in vecs]   # Convert numpy arrays to Python lists


# ── Async public API ───────────────────────────────────────────────────────────
# These are the functions called by the rest of the application.
# loop.run_in_executor() moves the CPU work to the thread pool
# so the async event loop (and all HTTP endpoints) stay unblocked.

async def embed_passages(texts: list[str]) -> list[list[float]]:
    """
    Embed a list of document passages (chunks, concept names, answers).
    Uses "passage: " prefix — correct for stored content.
    Returns a list of 768-dim float vectors, one per input text.
    """
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(_EXECUTOR, _encode_texts, texts, False)


async def embed_query(text: str) -> list[float]:
    """
    Embed a single search query or comparison text.
    Uses "query: " prefix — correct for search and answer grading.
    Returns a single 768-dim float vector.
    """
    loop = asyncio.get_event_loop()
    results = await loop.run_in_executor(_EXECUTOR, _encode_texts, [text], True)
    return results[0]


async def embed_queries(texts: list[str]) -> list[list[float]]:
    """Batch-embed student answers for grading (query: prefix)."""
    if not texts:
        return []
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(_EXECUTOR, _encode_texts, texts, True)
