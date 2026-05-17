"""Canonical-topic leaderboards + remap — shared by /leaderboards and /performance routes."""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.canonical_topic import CanonicalTopic
from app.models.concept import Concept
from app.models.document import Document
from app.models.exam import Attempt, Exam
from app.models.user import User
from app.schemas.leaderboard import (
    CanonicalTopicListResponse,
    CanonicalTopicPublic,
    LeaderboardEntry,
    RemapMyConceptsResponse,
    TopicLeaderboardResponse,
)
from app.services.canonical_matching import remap_document_concepts

log = logging.getLogger(__name__)

# Keep in sync with alembic 0012 seed
DEFAULT_CANONICAL_TOPICS: list[tuple[str, str, str]] = [
    ("knn", "K-Nearest Neighbors", "Instance-based classification and regression using the k closest training examples in feature space."),
    ("linear-regression", "Linear Regression", "Modeling a linear relationship between features and a continuous target variable."),
    ("logistic-regression", "Logistic Regression", "Classification using a logistic (sigmoid) link for binary or multinomial outcomes."),
    ("decision-trees", "Decision Trees", "Tree-structured models that split on features for classification or regression."),
    ("random-forest", "Random Forest", "Ensemble of decision trees trained with bagging and feature randomness."),
    ("svm", "Support Vector Machines", "Maximum-margin classifiers using kernels to separate classes."),
    ("naive-bayes", "Naive Bayes", "Probabilistic classifiers assuming conditional independence of features given the class."),
    ("gradient-boosting", "Gradient Boosting", "Sequential ensemble that fits weak learners to negative gradients of a loss."),
    ("neural-networks", "Neural Networks", "Layers of connected units with nonlinear activations for representation learning."),
    ("cross-validation", "Cross-Validation", "Resampling to estimate model performance and reduce overfitting to a single split."),
    ("overfitting", "Overfitting", "When a model fits training noise and generalizes poorly to new data."),
    ("precision-recall", "Precision and Recall", "Classification metrics for positive class quality and coverage."),
    ("k-means", "K-Means Clustering", "Partitioning data into k clusters by minimizing within-cluster variance."),
    ("pca", "Principal Component Analysis", "Linear dimensionality reduction via orthogonal axes of maximum variance."),
    ("regularization", "Regularization", "Penalties (e.g. L1/L2) to constrain model complexity and improve generalization."),
    ("gradient-descent", "Gradient Descent", "Optimization by stepping opposite to the gradient of a loss function."),
    ("confusion-matrix", "Confusion Matrix", "Tabular summary of predicted vs actual class counts."),
    ("roc-auc", "ROC and AUC", "Receiver operating characteristic curve and area under it for classifier ranking."),
    ("hyperparameter-tuning", "Hyperparameter Tuning", "Selecting model settings via search and validation."),
    ("feature-engineering", "Feature Engineering", "Constructing and transforming inputs to improve model performance."),
]


async def seed_canonical_topics_if_empty(db: AsyncSession) -> int:
    """Insert default rows if the table has none. Returns number of rows inserted."""
    try:
        cnt = await db.scalar(select(func.count()).select_from(CanonicalTopic))
    except Exception as exc:
        log.warning("canonical_topics table missing or unreadable (run alembic upgrade): %s", exc)
        return 0
    if cnt and cnt > 0:
        return 0
    for slug, title, desc in DEFAULT_CANONICAL_TOPICS:
        db.add(CanonicalTopic(slug=slug, title=title, description=desc, embedding=None))
    await db.flush()
    log.info("Seeded %d canonical topic rows (was empty)", len(DEFAULT_CANONICAL_TOPICS))
    return len(DEFAULT_CANONICAL_TOPICS)


async def ensure_canonical_topics_seeded(db: AsyncSession) -> None:
    """Seed default rows if the table is empty; commit so other requests see them."""
    n = await seed_canonical_topics_if_empty(db)
    if n:
        await db.commit()


async def list_canonical_topics_svc(
    db: AsyncSession,
    settings: Any,
) -> CanonicalTopicListResponse:
    await ensure_canonical_topics_seeded(db)
    result = await db.execute(select(CanonicalTopic).order_by(CanonicalTopic.title))
    rows = list(result.scalars().all())
    return CanonicalTopicListResponse(
        topics=[CanonicalTopicPublic.model_validate(t) for t in rows],
        match_threshold=float(getattr(settings, "CANONICAL_TOPIC_MATCH_THRESHOLD", 0.78)),
    )


async def leaderboard_for_topic_svc(
    db: AsyncSession,
    settings: Any,
    slug: str,
) -> TopicLeaderboardResponse:
    await ensure_canonical_topics_seeded(db)
    topic = (
        await db.execute(select(CanonicalTopic).where(CanonicalTopic.slug == slug))
    ).scalar_one_or_none()
    if topic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown topic slug.")

    stmt = (
        select(Attempt)
        .join(Exam, Attempt.exam_id == Exam.id)
        .where(
            Attempt.status == "graded",
            Attempt.score.is_not(None),
            Attempt.total.is_not(None),
            Attempt.total > 0,
        )
    )
    attempts = list((await db.execute(stmt)).scalars().all())

    concept_ids: set[uuid.UUID] = set()
    for a in attempts:
        pcs = a.per_concept_scores or {}
        if not isinstance(pcs, dict):
            continue
        for k in pcs:
            if k == "__none__":
                continue
            try:
                concept_ids.add(uuid.UUID(k))
            except (ValueError, TypeError):
                continue

    concept_to_topic: dict[str, uuid.UUID | None] = {}
    if concept_ids:
        cr = await db.execute(
            select(Concept.id, Concept.canonical_topic_id).where(Concept.id.in_(concept_ids))
        )
        for cid, tid in cr.all():
            concept_to_topic[str(cid)] = tid

    per_user_best: dict[uuid.UUID, float] = {}
    per_user_attempts: dict[uuid.UUID, int] = defaultdict(int)

    for a in attempts:
        pcs = a.per_concept_scores or {}
        if not isinstance(pcs, dict):
            continue
        num = 0
        den = 0
        for cid_str, row in pcs.items():
            if cid_str == "__none__" or not isinstance(row, dict):
                continue
            if concept_to_topic.get(cid_str) != topic.id:
                continue
            num += float(row.get("score", 0) or 0)
            den += int(row.get("total", 0) or 0)
        if den <= 0:
            continue
        pct = round(num / den * 100, 1)
        uid = a.user_id
        per_user_attempts[uid] += 1
        if uid not in per_user_best or pct > per_user_best[uid]:
            per_user_best[uid] = pct

    th = float(getattr(settings, "CANONICAL_TOPIC_MATCH_THRESHOLD", 0.78))

    if not per_user_best:
        return TopicLeaderboardResponse(
            topic=CanonicalTopicPublic.model_validate(topic),
            match_threshold=th,
            entries=[],
        )

    user_ids = list(per_user_best.keys())
    ur = await db.execute(select(User).where(User.id.in_(user_ids)))
    users = {u.id: u for u in ur.scalars().all()}

    entries = [
        LeaderboardEntry(
            user_id=uid,
            username=users[uid].username if uid in users else "unknown",
            best_percentage=per_user_best[uid],
            attempts_count=per_user_attempts[uid],
        )
        for uid in sorted(per_user_best, key=lambda u: per_user_best[u], reverse=True)
    ]

    return TopicLeaderboardResponse(
        topic=CanonicalTopicPublic.model_validate(topic),
        match_threshold=th,
        entries=entries,
    )


async def remap_my_concepts_svc(
    db: AsyncSession,
    settings: Any,
    current_user: User,
) -> RemapMyConceptsResponse:
    await ensure_canonical_topics_seeded(db)

    dr = await db.execute(select(Document.id).where(Document.user_id == current_user.id))
    doc_ids = [row[0] for row in dr.all()]
    total_linked = 0
    try:
        for did in doc_ids:
            total_linked += await remap_document_concepts(db, did, settings)
        await db.commit()
    except HTTPException:
        await db.rollback()
        raise
    except Exception as exc:
        await db.rollback()
        log.exception("Canonical remap failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Remap failed: embedding model could not run. "
                "Install `sentence-transformers` in the backend venv and ensure "
                f"`{getattr(settings, 'EMBEDDING_MODEL', 'intfloat/multilingual-e5-base')}` can download. "
                f"Error: {exc!s}"
            ),
        ) from exc

    return RemapMyConceptsResponse(
        documents_processed=len(doc_ids),
        concepts_linked=total_linked,
    )
