# =============================================================================
#  canonical_matching.py — Map student concepts to global ML/AI topics (Phase 9)
#
#  WHAT IT DOES:
#  After extracting concepts from a student's document (knowledge graph phase),
#  this service links each concept to one of 20 pre-seeded "canonical topics"
#  (e.g., KNN, SVM, Neural Networks, Gradient Boosting, etc.)
#
#  WHY?
#  Different students upload different PDFs. One PDF calls it "KNN", another
#  calls it "K-Nearest Neighbors". Canonical matching links both to the same
#  global topic so we can compare student performance across documents and
#  build cross-student leaderboards.
#
#  HOW IT WORKS:
#  1. Each canonical topic is embedded using the same E5 model.
#  2. Each student concept is embedded (if not already in the DB).
#  3. Cosine similarity = dot product of two L2-normalized vectors.
#  4. If best_score >= CANONICAL_TOPIC_MATCH_THRESHOLD (0.78):
#       → concept.canonical_topic_id = that topic's ID
#       → concept.canonical_match_score = the similarity score
#  5. Else → concept stays unlinked (stays private to that document)
#
#  CALLED FROM:
#    backend/app/routers/concepts.py → after extracting concepts from a document
#    backend/app/routers/leaderboards.py → POST /leaderboards/remap-my-concepts
# =============================================================================

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.canonical_topic import CanonicalTopic
from app.models.concept import Concept
from app.services.embedding import embed_passages   # E5 embedding model

log = logging.getLogger(__name__)


def _dot(a: list[float], b: list[float]) -> float:
    """
    Compute the dot product of two vectors.
    Since E5 embeddings are L2-normalized, this equals cosine similarity.
    Returns -1.0 if vectors have different lengths (invalid comparison).
    """
    if len(a) != len(b):
        return -1.0
    return sum(x * y for x, y in zip(a, b, strict=True))


def _best_canonical(
    concept_vec: list[float],
    topics: list[CanonicalTopic],
) -> tuple[uuid.UUID | None, float]:
    """
    Find the canonical topic most similar to a concept's embedding.

    Iterates all canonical topics, computes cosine similarity with each,
    and returns (best_topic_id, best_score).

    Returns (None, -1.0) if no topics have valid embeddings.
    """
    best_id: uuid.UUID | None = None
    best_score = -1.0
    for t in topics:
        if not t.embedding or len(t.embedding) != len(concept_vec):
            continue   # Skip topics without embeddings (shouldn't happen)
        s = _dot(concept_vec, t.embedding)
        if s > best_score:
            best_score = s
            best_id = t.id
    return best_id, best_score


async def ensure_canonical_topic_embeddings(db: AsyncSession, settings: Any) -> int:
    """
    Embed any canonical topics that don't yet have embedding vectors.

    The 20 canonical topics are seeded in the database as plain text records.
    This function runs the embedding model on any that are missing vectors.
    Returns the count of topics that were updated.
    """
    result = await db.execute(select(CanonicalTopic).where(CanonicalTopic.embedding.is_(None)))
    missing = list(result.scalars().all())
    if not missing:
        return 0   # All topics already have embeddings — nothing to do

    # Build text for each topic: "title. description"
    texts: list[str] = []
    for t in missing:
        texts.append(f"{t.title}. {t.description or ''}".strip() or t.title)

    # Embed all missing topics in one batch (efficient)
    vecs = await embed_passages(texts)
    for t, v in zip(missing, vecs, strict=True):
        t.embedding = v

    await db.flush()
    log.info("Embedded %d canonical topic(s)", len(missing))
    return len(missing)


async def remap_document_concepts(
    db: AsyncSession,
    document_id: uuid.UUID,
    settings: Any,
) -> int:
    """
    Link each concept in the document to its best matching canonical topic.

    For each concept:
      1. Get its embedding (or compute one if missing)
      2. Compare with all canonical topic embeddings via cosine similarity
      3. If best_score >= threshold (0.78) → link to that canonical topic
      4. Otherwise → leave unlinked (canonical_topic_id = None)

    Returns the number of concepts that were successfully linked.
    """
    # First make sure all 20 canonical topics have embeddings
    await ensure_canonical_topic_embeddings(db, settings)

    # Load all canonical topics that have embeddings
    t_result = await db.execute(
        select(CanonicalTopic).where(CanonicalTopic.embedding.is_not(None))
    )
    topics = list(t_result.scalars().all())
    if not topics:
        log.warning("No canonical topics with embeddings — skipping remap for doc %s", document_id)
        return 0

    # Load all concepts for this document
    c_result = await db.execute(select(Concept).where(Concept.document_id == document_id))
    concepts = list(c_result.scalars().all())

    # Get the similarity threshold from settings (default: 0.78)
    threshold: float = float(getattr(settings, "CANONICAL_TOPIC_MATCH_THRESHOLD", 0.78))
    assigned = 0

    for c in concepts:
        vec = c.embedding

        # If concept has no embedding yet, generate one from name + description
        if not vec:
            text = f"{c.name}. {c.description or ''}".strip()
            if not text:
                # Can't embed an empty string — leave unlinked
                c.canonical_topic_id = None
                c.canonical_match_score = None
                continue
            vec = (await embed_passages([text]))[0]
            c.embedding = vec   # Store for future use

        # Find the most similar canonical topic
        best_id, best_score = _best_canonical(vec, topics)

        if best_id is not None and best_score >= threshold:
            # Good match — link to the canonical topic
            c.canonical_topic_id = best_id
            c.canonical_match_score = round(float(best_score), 4)   # Store similarity score
            assigned += 1
        else:
            # No good match — leave unlinked
            c.canonical_topic_id = None
            c.canonical_match_score = None

    await db.flush()   # Write changes without full commit (caller commits)
    return assigned
