from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.deps import get_current_active_user
from app.database import get_db
from app.models.concept import Concept
from app.models.document import Document
from app.models.exam import Attempt, Exam
from app.models.study import Flashcard, Question, Summary
from app.models.user import User
from app.schemas.leaderboard import (
    CanonicalTopicListResponse,
    RemapMyConceptsResponse,
    TopicLeaderboardResponse,
)
from app.schemas.performance import (
    ActivityStats,
    FlashcardReadIn,
    FlashcardReadOut,
    PerformanceConceptScore,
    StudentPerformanceOverview,
)
from app.services.activity_store import get_flashcards_read_count, mark_flashcards_read
from app.services.leaderboard_service import (
    leaderboard_for_topic_svc,
    list_canonical_topics_svc,
    remap_my_concepts_svc,
)

router = APIRouter(prefix="/performance", tags=["Performance"])


@router.post("/flashcards/read", response_model=FlashcardReadOut)
async def track_flashcard_reads(
    body: FlashcardReadIn,
    current_user: User = Depends(get_current_active_user),
) -> FlashcardReadOut:
    tracked, total = mark_flashcards_read(str(current_user.id), body.flashcard_ids)
    return FlashcardReadOut(tracked=tracked, total_unique_read=total)


@router.get("/overview", response_model=StudentPerformanceOverview)
async def get_performance_overview(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> StudentPerformanceOverview:
    user_id = current_user.id

    uploaded = await db.scalar(
        select(func.count(Document.id)).where(Document.user_id == user_id)
    )
    ready = await db.scalar(
        select(func.count(Document.id)).where(
            Document.user_id == user_id, Document.status == "ready"
        )
    )
    flashcards = await db.scalar(
        select(func.count(Flashcard.id))
        .join(Document, Flashcard.document_id == Document.id)
        .where(Document.user_id == user_id)
    )
    summaries = await db.scalar(
        select(func.count(Summary.id))
        .join(Document, Summary.document_id == Document.id)
        .where(Document.user_id == user_id)
    )
    questions = await db.scalar(
        select(func.count(Question.id))
        .join(Document, Question.document_id == Document.id)
        .where(Document.user_id == user_id)
    )
    exams_created = await db.scalar(
        select(func.count(Exam.id)).where(Exam.user_id == user_id)
    )
    graded_attempts = list(
        (
            await db.execute(
                select(Attempt)
                .join(Exam, Attempt.exam_id == Exam.id)
                .where(
                    Attempt.user_id == user_id,
                    Attempt.status.in_(["submitted", "graded"]),
                )
            )
        )
        .scalars()
        .all()
    )

    percentages: list[float] = []
    aggregate: dict[str, dict[str, float]] = defaultdict(
        lambda: {"score": 0.0, "total": 0.0}
    )
    for attempt in graded_attempts:
        if attempt.score is not None and attempt.total and attempt.total > 0:
            percentages.append(round((attempt.score / attempt.total) * 100, 1))
        pcs = attempt.per_concept_scores or {}
        if not isinstance(pcs, dict):
            continue
        for concept_id, row in pcs.items():
            if concept_id == "__none__" or not isinstance(row, dict):
                continue
            s = float(row.get("score", 0) or 0)
            t = float(row.get("total", 0) or 0)
            if t <= 0:
                continue
            aggregate[concept_id]["score"] += s
            aggregate[concept_id]["total"] += t

    concept_name_rows = await db.execute(
        select(Concept.id, Concept.name)
        .join(Document, Concept.document_id == Document.id)
        .where(Document.user_id == user_id)
    )
    concept_name_map = {str(cid): name for cid, name in concept_name_rows.all()}

    concept_scores: list[PerformanceConceptScore] = []
    for concept_id, agg in aggregate.items():
        total = int(agg["total"])
        if total <= 0:
            continue
        score = float(agg["score"])
        pct = round((score / total) * 100, 1)
        concept_scores.append(
            PerformanceConceptScore(
                concept_id=concept_id,
                concept_name=concept_name_map.get(concept_id, f"Concept {concept_id[:8]}"),
                score=score,
                total=total,
                percentage=pct,
            )
        )
    concept_scores.sort(key=lambda x: x.percentage, reverse=True)
    strengths = concept_scores[:3]
    weaknesses = sorted(concept_scores, key=lambda x: x.percentage)[:3]

    recs: list[str] = []
    for weak in weaknesses:
        recs.append(
            f"Review '{weak.concept_name}' with targeted flashcards and retake one short quiz this week."
        )
    if not recs:
        recs.append("Keep a steady revision rhythm: 15-20 flashcards daily and one weekly exam.")

    flashcards_read = get_flashcards_read_count(str(user_id))
    avg_score = round(sum(percentages) / len(percentages), 1) if percentages else 0.0
    best_score = max(percentages) if percentages else 0.0
    activity = ActivityStats(
        courses_uploaded=int(uploaded or 0),
        courses_ready=int(ready or 0),
        flashcards_created=int(flashcards or 0),
        flashcards_read=int(flashcards_read),
        summaries_generated=int(summaries or 0),
        questions_generated=int(questions or 0),
        exams_created=int(exams_created or 0),
        exams_taken=len(graded_attempts),
        avg_exam_score=avg_score,
        best_exam_score=best_score,
    )

    if weaknesses:
        weak_names = ", ".join(w.concept_name for w in weaknesses)
        summary = (
            f"You are doing well overall, but your weakest topics are {weak_names}. "
            "Focus your next sessions on these areas to raise your exam score quickly."
        )
    else:
        summary = (
            "Great consistency so far. Keep practicing with flashcards and regular exams "
            "to maintain momentum and improve long-term retention."
        )

    return StudentPerformanceOverview(
        activity=activity,
        strengths=strengths,
        weaknesses=weaknesses,
        recommendations=recs,
        summary=summary,
    )


# ── Canonical topics / leaderboards (alias paths; see module docstring) ──────────


@router.get(
    "/leaderboard-topics",
    response_model=CanonicalTopicListResponse,
    tags=["Leaderboards"],
    summary="List canonical topics (alias of /leaderboards/topics)",
)
async def performance_list_leaderboard_topics(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> CanonicalTopicListResponse:
    _ = current_user
    return await list_canonical_topics_svc(db, settings)


@router.get(
    "/leaderboard-topics/{slug}",
    response_model=TopicLeaderboardResponse,
    tags=["Leaderboards"],
    summary="Topic leaderboard (alias of /leaderboards/topics/{slug})",
)
async def performance_topic_leaderboard(
    slug: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> TopicLeaderboardResponse:
    _ = current_user
    return await leaderboard_for_topic_svc(db, settings, slug)


@router.post(
    "/remap-my-concepts",
    response_model=RemapMyConceptsResponse,
    tags=["Leaderboards"],
    summary="Remap concepts to canonical topics (alias of /leaderboards/remap-my-concepts)",
)
async def performance_remap_my_concepts(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> RemapMyConceptsResponse:
    return await remap_my_concepts_svc(db, settings, current_user)
