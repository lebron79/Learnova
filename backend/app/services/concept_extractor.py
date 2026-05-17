# =============================================================================
#  concept_extractor.py — Knowledge Graph Construction (Phase 5)
#
#  WHAT IT DOES:
#  Sends document chunks to an LLM and extracts structured concepts with
#  relationships. These concepts become the NODES and EDGES of the knowledge graph.
#
#  PIPELINE:
#  1. GROUP chunks into batches (8,000 chars each, max 12 concepts per batch)
#  2. CALL LLM concurrently (up to 3 parallel calls) for each batch:
#       LLM returns: { name, description, related_to[], part_of[] }
#  3. DEDUPLICATE via cosine similarity (threshold 0.88):
#       "KNN" ≈ "K-Nearest Neighbor" → merge into one concept
#  4. REMAP EVIDENCE: link each concept to the chunks that mention it
#
#  KNOWLEDGE GRAPH STRUCTURE:
#  - Nodes: each unique concept (name + description + embedding)
#  - Edges (concept_edges table):
#      "related_to" → semantic relationship between peers
#      "part_of"    → hierarchical relationship (sub-concept of broader concept)
#
#  LLM ROUTING (priority order):
#  1. OpenAI-compatible REST API  (OPENAI_API_KEY set in .env)
#  2. Ollama /api/chat            (OLLAMA_BASE_URL set in .env, runs locally)
#  3. No-op fallback              (returns empty list — no LLM configured)
#
#  DEDUPLICATION DETAIL:
#  - Embed all concept names using multilingual-e5-base
#  - Compute pairwise cosine similarity (dot product of normalized vectors)
#  - Greedy O(n²) merge: if sim >= 0.88 → keep the first, drop the duplicate
#  - Fallback: case-insensitive name match if embedding model unavailable
#
#  CALLED FROM:
#  backend/app/routers/concepts.py → POST /concepts/extract/{document_id}
# =============================================================================

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import httpx
import numpy as np

log = logging.getLogger(__name__)

# ── Key constants — tunable without code changes ──────────────────────────────

# Cosine similarity threshold for merging duplicate concepts.
# 0.88 = "KNN" and "K-Nearest Neighbors" are duplicates, but
#        "KNN" and "SVM" are not (even though both are classifiers).
DEDUP_THRESHOLD      = 0.88

# Max characters sent to the LLM in one call.
# Larger batches = fewer LLM calls (cheaper) but less precision per concept.
BATCH_CHARS          = 8_000

# Max concepts the LLM is asked to extract per batch.
# Keeps the LLM response size manageable and improves JSON reliability.
MAX_CONCEPTS_PER_BATCH = 12

# How many LLM calls run simultaneously (OpenAI only — Ollama is sequential).
MAX_CONCURRENT       = 3


# ── Structured output types ────────────────────────────────────────────────────

@dataclass
class ExtractedConcept:
    name: str
    description: str
    related_to: list[str] = field(default_factory=list)
    part_of:    list[str] = field(default_factory=list)
    # filled after deduplication
    canonical_name: str = ""
    embedding: list[float] = field(default_factory=list)


@dataclass
class ExtractionResult:
    concepts: list[ExtractedConcept]
    # mapping: concept_name → list of chunk_ids that support it
    chunk_evidence: dict[str, list[str]]   # name → [chunk_id, ...]
    # mapping: concept_name → short evidence text from the chunk
    evidence_texts: dict[str, str]         # name → excerpt


# ── LLM prompt ────────────────────────────────────────────────────────────────
# The system prompt instructs the LLM to return ONLY a JSON object.
# The user prompt provides the actual text excerpt to analyze.
# Temperature=0.1 keeps responses consistent and not too creative.

_SYSTEM_PROMPT = """\
You are a knowledge extraction assistant for an educational platform.
Extract key academic concepts from the provided text and return ONLY valid JSON.

Rules:
- "name"        : short label (1–5 words, title case)
- "description" : 1 sentence definition grounded in the excerpt
- "related_to"  : names of OTHER concepts in this response that are meaningfully related
- "part_of"     : names of BROADER concepts in this response that this is a sub-concept of
- Return 3–12 focused concepts. Skip trivial or overly generic terms.
- Return ONLY the JSON object below — no markdown, no explanation.

{
  "concepts": [
    {"name": "...", "description": "...", "related_to": ["..."], "part_of": ["..."]}
  ]
}"""

_USER_TEMPLATE = """\
Extract concepts from the following course excerpt:

---
{text}
---
"""


# ── LLM drivers ───────────────────────────────────────────────────────────────
# Two drivers for two backends. Both send the same system + user prompt.
# _call_openai uses response_format: json_object for guaranteed JSON output.
# _call_ollama uses format: "json" (Ollama's equivalent).

async def _call_openai(text: str, settings: Any) -> list[ExtractedConcept]:
    """Call OpenAI-compatible endpoint (async, json mode)."""
    headers = {
        "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.OPENAI_MODEL,
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": _USER_TEMPLATE.format(text=text)},
        ],
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
    }
    base_url = getattr(settings, "OPENAI_BASE_URL", "https://api.openai.com/v1")
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(f"{base_url}/chat/completions", json=payload, headers=headers)
        resp.raise_for_status()
    raw = resp.json()["choices"][0]["message"]["content"]
    return _parse_llm_json(raw)


async def _call_ollama(text: str, settings: Any) -> list[ExtractedConcept]:
    """Use /api/chat (system+user messages) for better structured JSON output."""
    payload = {
        "model":  settings.OLLAMA_MODEL,
        "stream": False,
        "format": "json",
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user",   "content": _USER_TEMPLATE.format(text=text)},
        ],
        "options": {"temperature": 0.1, "num_predict": 1024},
    }
    async with httpx.AsyncClient(timeout=90) as client:
        resp = await client.post(
            f"{settings.OLLAMA_BASE_URL}/api/chat",
            json=payload,
        )
        resp.raise_for_status()
    raw = resp.json().get("message", {}).get("content", "{}")
    return _parse_llm_json(raw)


def _parse_llm_json(raw: str) -> list[ExtractedConcept]:
    """Parse and validate the LLM JSON response."""
    raw = re.sub(r"```(?:json)?", "", raw).strip().rstrip("`")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        log.warning("LLM returned invalid JSON (%s…): %s", raw[:120], exc)
        return []

    concepts: list[ExtractedConcept] = []
    for item in data.get("concepts", []):
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        concepts.append(
            ExtractedConcept(
                name=name,
                description=str(item.get("description", "")).strip(),
                related_to=[str(r).strip() for r in item.get("related_to", []) if r],
                part_of=[str(p).strip() for p in item.get("part_of", []) if p],
            )
        )
    return concepts[:MAX_CONCEPTS_PER_BATCH]


async def check_llm_reachable(settings: Any) -> None:
    """
    Raise a RuntimeError with a human-readable message if no LLM is configured
    or if the configured backend cannot be reached.
    Called once per extraction request before the batch loop starts.
    """
    if getattr(settings, "OPENAI_API_KEY", ""):
        # Validate by listing models — light request
        try:
            base = getattr(settings, "OPENAI_BASE_URL", "https://api.openai.com/v1")
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(f"{base}/models",
                                     headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"})
                r.raise_for_status()
        except Exception as exc:
            raise RuntimeError(
                f"OpenAI API is not reachable ({exc}). "
                "Check OPENAI_API_KEY and OPENAI_BASE_URL in your .env."
            ) from exc
        return

    if getattr(settings, "OLLAMA_BASE_URL", ""):
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                r = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
                r.raise_for_status()
        except Exception as exc:
            raise RuntimeError(
                f"Ollama is not reachable at {settings.OLLAMA_BASE_URL} ({exc}). "
                "Start Ollama with 'ollama serve' and pull your model: "
                f"'ollama pull {settings.OLLAMA_MODEL}'."
            ) from exc
        return

    raise RuntimeError(
        "No LLM configured. Set OPENAI_API_KEY or OLLAMA_BASE_URL in backend/.env "
        "and restart the server."
    )


async def _extract_from_text(text: str, settings: Any) -> list[ExtractedConcept]:
    """Route to the appropriate LLM driver; propagate connection errors."""
    if getattr(settings, "OPENAI_API_KEY", ""):
        return await _call_openai(text, settings)
    if getattr(settings, "OLLAMA_BASE_URL", ""):
        return await _call_ollama(text, settings)
    return []


# ── Deduplication ──────────────────────────────────────────────────────────────
# After running LLM extraction across many batches, many concepts overlap
# (e.g. "K-Nearest Neighbors" from batch 1 and "KNN" from batch 7).
# This section embeds all concept names and merges near-duplicates.

def _cosine(a: list[float], b: list[float]) -> float:
    va, vb = np.array(a, dtype=np.float32), np.array(b, dtype=np.float32)
    denom = np.linalg.norm(va) * np.linalg.norm(vb)
    if denom == 0:
        return 0.0
    return float(np.dot(va, vb) / denom)


async def _deduplicate(
    concepts: list[ExtractedConcept],
) -> tuple[list[ExtractedConcept], dict[str, list[float]]]:
    """
    Embed concept names and merge near-duplicates.
    Returns (deduplicated_concepts, name→embedding_map).
    """
    from app.services.embedding import embed_passages  # lazy import

    if not concepts:
        return [], {}

    names = [c.name for c in concepts]
    try:
        embeddings: list[list[float]] = await embed_passages(names)
    except Exception as exc:
        log.warning("Embedding model unavailable (%s) — falling back to name-based dedup", exc)
        # Fallback: simple case-insensitive name dedup, no embeddings
        seen: dict[str, ExtractedConcept] = {}
        for concept in concepts:
            key = concept.name.strip().lower()
            if key not in seen:
                concept.canonical_name = concept.name
                seen[key] = concept
            else:
                concept.canonical_name = seen[key].name
        return list(seen.values()), {}
    name_to_emb: dict[str, list[float]] = dict(zip(names, embeddings))

    # Greedy deduplication: O(n²) — acceptable for typical concept counts (<200)
    kept:      list[ExtractedConcept] = []
    kept_embs: list[list[float]]       = []

    for concept, emb in zip(concepts, embeddings):
        for ki, ke in enumerate(kept_embs):
            if _cosine(emb, ke) >= DEDUP_THRESHOLD:
                concept.canonical_name = kept[ki].name
                log.debug("Dedup: %r → %r", concept.name, kept[ki].name)
                break
        else:
            concept.canonical_name = concept.name
            concept.embedding = emb          # store so router reuses it
            kept.append(concept)
            kept_embs.append(emb)

    return kept, name_to_emb


# ── Main public API ────────────────────────────────────────────────────────────

# Type alias for progress streaming
ProgressCallback = Callable[[int, int, int], Awaitable[None]]
"""Called with (batches_done, total_batches, raw_concepts_so_far)."""


async def extract_concepts_for_document(
    chunks: list[Any],
    settings: Any,
    on_progress: ProgressCallback | None = None,
) -> ExtractionResult:
    """
    Full pipeline with parallel batch processing.

    Args:
        chunks:      ORM Chunk objects (.id, .content).
        settings:    App settings (LLM config).
        on_progress: Optional async callback(batches_done, total, raw_count).
    """
    if not chunks:
        return ExtractionResult(concepts=[], chunk_evidence={}, evidence_texts={})

    # ── Build batches ──────────────────────────────────────────────────────────
    batches: list[tuple[str, list[str]]] = []
    batch_text = ""
    batch_ids:  list[str] = []

    for chunk in chunks:
        text = chunk.content or ""
        if len(batch_text) + len(text) > BATCH_CHARS and batch_text:
            batches.append((batch_text, list(batch_ids)))
            batch_text = ""
            batch_ids  = []
        batch_text += f"\n\n{text}"
        batch_ids.append(str(chunk.id))
    if batch_text:
        batches.append((batch_text, list(batch_ids)))

    total_batches = len(batches)
    log.info("Concept extraction: %d batches from %d chunks", total_batches, len(chunks))

    # ── Run batches concurrently (bounded by semaphore) ────────────────────────
    sem = asyncio.Semaphore(MAX_CONCURRENT)
    all_raw:        list[ExtractedConcept] = []
    chunk_evidence: dict[str, list[str]]  = {}
    evidence_texts: dict[str, str]        = {}
    completed = 0

    async def process_batch(idx: int, text: str, cids: list[str]) -> None:
        nonlocal completed
        async with sem:
            try:
                extracted = await _extract_from_text(text, settings)
            except Exception as exc:
                log.warning("Batch %d/%d failed: %s", idx + 1, total_batches, exc)
                extracted = []
        for concept in extracted:
            all_raw.append(concept)
            chunk_evidence.setdefault(concept.name, []).extend(cids)
            if concept.name not in evidence_texts:
                evidence_texts[concept.name] = text[:300].replace("\n", " ").strip()
        completed += 1
        log.debug("Batch %d/%d → %d concepts", idx + 1, total_batches, len(extracted))
        if on_progress:
            await on_progress(completed, total_batches, len(all_raw))

    await asyncio.gather(*(
        process_batch(i, text, cids)
        for i, (text, cids) in enumerate(batches)
    ))

    # ── Deduplicate via embeddings ─────────────────────────────────────────────
    deduped, name_to_emb = await _deduplicate(all_raw)

    # ── Remap evidence to canonical names ─────────────────────────────────────
    canon_evidence: dict[str, list[str]] = {}
    canon_texts:    dict[str, str]       = {}
    for raw_c in all_raw:
        canon = raw_c.canonical_name or raw_c.name
        canon_evidence.setdefault(canon, []).extend(chunk_evidence.get(raw_c.name, []))
        if canon not in canon_texts:
            canon_texts[canon] = evidence_texts.get(raw_c.name, "")
    for name in canon_evidence:
        canon_evidence[name] = list(dict.fromkeys(canon_evidence[name]))

    log.info(
        "Extraction complete: %d concepts (deduped from %d raw), %d batches",
        len(deduped), len(all_raw), total_batches,
    )
    return ExtractionResult(
        concepts=deduped,
        chunk_evidence=canon_evidence,
        evidence_texts=canon_texts,
    )
