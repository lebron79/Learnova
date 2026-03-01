"""
Exam Engine router — Phase 7

Endpoints
─────────
  POST   /exams/generate                              Build an exam from the question bank
  GET    /exams/                                      List the user's exams
  GET    /exams/{exam_id}                             Get exam + questions (answers hidden)
  DELETE /exams/{exam_id}                             Delete an exam
  POST   /exams/{exam_id}/attempts                    Start a new attempt
  GET    /exams/{exam_id}/attempts                    List attempts for this exam
  GET    /exams/{exam_id}/attempts/{attempt_id}       Get attempt (with result if submitted)
  POST   /exams/{exam_id}/attempts/{attempt_id}/submit  Submit answers → auto-grade MCQ

Blueprint logic
───────────────
  1. Pull all questions for the document (optionally filtered by concept_ids)
  2. Split by difficulty bucket (easy / medium / hard) using the requested fractions
  3. Within each bucket: round-robin across unique concepts to maximise diversity
  4. Fill remainder from any available questions if bucket is short
  5. Shuffle final list and assign sequential positions
"""

from __future__ import annotations

import asyncio
import random
import uuid
import logging
from datetime import datetime, timezone
from typing import Sequence

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.deps import get_current_active_user
from app.database import get_db
from app.models.document import Document
from app.models.exam import Attempt, Exam, ExamQuestion
from app.models.study import Question
from app.models.user import User
from app.schemas.exam import (
    AttemptHistoryItem,
    AttemptHistoryResponse,
    AttemptOut,
    AttemptResult,
    AttemptSubmit,
    ExamCreate,
    ExamDetail,
    ExamGenerateResponse,
    ExamListResponse,
    ExamOut,
    ExamQuestionOut,
    ExamQuestionReview,
)
from app.services.grader import (
    compute_per_concept_scores,
    grade_question,
    results_to_dict,
)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/exams", tags=["Exam Engine"])


# ══════════════════════════════════════════════════════════════════════════════
# Internal helpers
# ══════════════════════════════════════════════════════════════════════════════

async def _owned_doc(
    document_id: uuid.UUID,
    user: User,
    db: AsyncSession,
) -> Document:
    doc = (
        await db.execute(
            select(Document).where(
                Document.id == document_id,
                Document.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return doc


async def _owned_exam(
    exam_id: uuid.UUID,
    user: User,
    db: AsyncSession,
    *,
    load_questions: bool = False,
) -> Exam:
    stmt = select(Exam).where(Exam.id == exam_id, Exam.user_id == user.id)
    if load_questions:
        stmt = stmt.options(
            selectinload(Exam.exam_questions).selectinload(ExamQuestion.question)
        )
    exam = (await db.execute(stmt)).scalar_one_or_none()
    if exam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found.")
    return exam


async def _owned_attempt(
    attempt_id: uuid.UUID,
    exam_id: uuid.UUID,
    user: User,
    db: AsyncSession,
) -> Attempt:
    attempt = (
        await db.execute(
            select(Attempt).where(
                Attempt.id == attempt_id,
                Attempt.exam_id == exam_id,
                Attempt.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if attempt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attempt not found.")
    return attempt


# ── Blueprint selection logic ─────────────────────────────────────────────────

def _select_questions(
    pool: Sequence[Question],
    total: int,
    easy_fraction: float,
    medium_fraction: float,
    hard_fraction: float,
) -> list[Question]:
    """
    Pick `total` questions from `pool` using the difficulty blueprint.
    Within each bucket, questions are interleaved by concept to maximise diversity.
    Falls back to the overall pool when a bucket is under-supplied.
    """
    buckets: dict[str, list[Question]] = {"easy": [], "medium": [], "hard": []}
    for q in pool:
        b = q.difficulty if q.difficulty in buckets else "medium"
        buckets[b].append(q)

    # Shuffle each bucket internally first
    for lst in buckets.values():
        random.shuffle(lst)

    def _interleave_by_concept(qs: list[Question]) -> list[Question]:
        """Round-robin by concept_id so questions are spread across topics."""
        concept_map: dict[str | None, list[Question]] = {}
        for q in qs:
            key = str(q.concept_id) if q.concept_id else None
            concept_map.setdefault(key, []).append(q)
        result: list[Question] = []
        while any(concept_map.values()):
            for key in list(concept_map.keys()):
                if concept_map[key]:
                    result.append(concept_map[key].pop(0))
                else:
                    del concept_map[key]
        return result

    n_easy   = round(total * easy_fraction)
    n_medium = round(total * medium_fraction)
    n_hard   = total - n_easy - n_medium  # absorb rounding error

    selected: list[Question] = []

    def _pick(bucket_key: str, n: int) -> list[Question]:
        ordered = _interleave_by_concept(buckets[bucket_key])
        if len(ordered) >= n:
            return ordered[:n]
        # Deficit: borrow from other buckets / full pool
        deficit = n - len(ordered)
        others = [q for q in pool if q not in ordered and q not in selected]
        random.shuffle(others)
        return ordered + others[:deficit]

    selected.extend(_pick("easy",   n_easy))
    selected.extend(_pick("medium", n_medium))
    selected.extend(_pick("hard",   n_hard))

    # De-duplicate preserving order
    seen: set[uuid.UUID] = set()
    deduped: list[Question] = []
    for q in selected:
        if q.id not in seen:
            seen.add(q.id)
            deduped.append(q)

    # If still short, fill from pool
    if len(deduped) < total:
        extras = [q for q in pool if q.id not in seen]
        random.shuffle(extras)
        deduped.extend(extras[: total - len(deduped)])

    random.shuffle(deduped)
    return deduped[:total]


def _exam_to_detail(exam: Exam) -> ExamDetail:
    questions = [
        ExamQuestionOut(
            id=eq.id,
            question_id=eq.question_id,
            position=eq.position,
            stem=eq.question.stem,
            question_type=eq.question.question_type,  # type: ignore[arg-type]
            options=eq.question.options,
            difficulty=eq.question.difficulty,
        )
        for eq in sorted(exam.exam_questions, key=lambda x: x.position)
    ]
    return ExamDetail(
        id=exam.id,
        document_id=exam.document_id,
        title=exam.title,
        description=exam.description,
        total_questions=exam.total_questions,
        time_limit_minutes=exam.time_limit_minutes,
        status=exam.status,
        created_at=exam.created_at,
        questions=questions,
    )


# ══════════════════════════════════════════════════════════════════════════════
# POST /exams/generate
# ══════════════════════════════════════════════════════════════════════════════

@router.post(
    "/generate",
    response_model=ExamGenerateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate an exam from the question bank using difficulty blueprint",
)
async def generate_exam(
    body: ExamCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ExamGenerateResponse:
    doc = await _owned_doc(body.document_id, current_user, db)

    # Validate fractions
    if body.easy_fraction + body.medium_fraction + body.hard_fraction > 1.01:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="easy_fraction + medium_fraction + hard_fraction must not exceed 1.0",
        )

    # ── Load question pool ────────────────────────────────────────────────────
    stmt = select(Question).where(Question.document_id == body.document_id)
    if body.concept_ids:
        stmt = stmt.where(Question.concept_id.in_(body.concept_ids))

    pool = list((await db.execute(stmt)).scalars().all())
    if not pool:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No questions found for this document. Run /study/generate first.",
        )

    actual_total = min(body.total_questions, len(pool))
    if actual_total < body.total_questions:
        log.warning(
            "Requested %d questions but only %d available — using %d",
            body.total_questions,
            len(pool),
            actual_total,
        )

    # ── Blueprint selection ───────────────────────────────────────────────────
    chosen = _select_questions(
        pool,
        actual_total,
        body.easy_fraction,
        body.medium_fraction,
        body.hard_fraction,
    )

    # ── Persist Exam + ExamQuestions ──────────────────────────────────────────
    exam = Exam(
        user_id=current_user.id,
        document_id=body.document_id,
        title=body.title,
        description=body.description,
        total_questions=len(chosen),
        time_limit_minutes=body.time_limit_minutes,
        status="ready",
    )
    db.add(exam)
    await db.flush()

    for pos, q in enumerate(chosen):
        db.add(ExamQuestion(exam_id=exam.id, question_id=q.id, position=pos))

    await db.commit()

    # Reload with relationships
    exam = await _owned_exam(exam.id, current_user, db, load_questions=True)

    return ExamGenerateResponse(
        exam=_exam_to_detail(exam),
        message=(
            f"Exam '{exam.title}' created with {exam.total_questions} questions "
            f"(requested: {body.total_questions}, available: {len(pool)})."
        ),
    )


# ══════════════════════════════════════════════════════════════════════════════
# GET /exams/history — all submitted attempts across exams
# ══════════════════════════════════════════════════════════════════════════════

@router.get(
    "/history",
    response_model=AttemptHistoryResponse,
    summary="List all submitted/graded attempts across all exams for the current user",
)
async def exam_history(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> AttemptHistoryResponse:
    stmt = (
        select(Attempt)
        .join(Exam, Attempt.exam_id == Exam.id)
        .where(
            Attempt.user_id == current_user.id,
            Attempt.status.in_(["submitted", "graded"]),
        )
        .options(selectinload(Attempt.exam))
        .order_by(Attempt.submitted_at.desc())
    )
    rows = list((await db.execute(stmt)).scalars().all())

    items: list[AttemptHistoryItem] = []
    for a in rows:
        pct: float | None = None
        if a.score is not None and a.total and a.total > 0:
            pct = round(a.score / a.total * 100, 1)
        items.append(
            AttemptHistoryItem(
                id=a.id,
                exam_id=a.exam_id,
                user_id=a.user_id,
                status=a.status,
                score=a.score,
                total=a.total,
                started_at=a.started_at,
                submitted_at=a.submitted_at,
                percentage=pct,
                exam_title=a.exam.title,
                exam_description=a.exam.description,
                document_id=a.exam.document_id,
            )
        )

    return AttemptHistoryResponse(total=len(items), attempts=items)


# ══════════════════════════════════════════════════════════════════════════════
# GET /exams/
# ══════════════════════════════════════════════════════════════════════════════

@router.get(
    "/",
    response_model=ExamListResponse,
    summary="List all exams belonging to the current user",
)
async def list_exams(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ExamListResponse:
    rows = list(
        (
            await db.execute(
                select(Exam)
                .where(Exam.user_id == current_user.id)
                .order_by(Exam.created_at.desc())
            )
        ).scalars().all()
    )
    return ExamListResponse(total=len(rows), exams=[ExamOut.model_validate(e) for e in rows])


# ══════════════════════════════════════════════════════════════════════════════
# GET /exams/{exam_id}
# ══════════════════════════════════════════════════════════════════════════════

@router.get(
    "/{exam_id}",
    response_model=ExamDetail,
    summary="Get a single exam with questions (answers hidden)",
)
async def get_exam(
    exam_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ExamDetail:
    exam = await _owned_exam(exam_id, current_user, db, load_questions=True)
    return _exam_to_detail(exam)


# ══════════════════════════════════════════════════════════════════════════════
# DELETE /exams/{exam_id}
# ══════════════════════════════════════════════════════════════════════════════

@router.delete(
    "/{exam_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Delete an exam and all its attempts",
)
async def delete_exam(
    exam_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Response:
    exam = await _owned_exam(exam_id, current_user, db)
    await db.delete(exam)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ══════════════════════════════════════════════════════════════════════════════
# POST /exams/{exam_id}/attempts — start a new attempt
# ══════════════════════════════════════════════════════════════════════════════

@router.post(
    "/{exam_id}/attempts",
    response_model=AttemptOut,
    status_code=status.HTTP_201_CREATED,
    summary="Start a new attempt for this exam",
)
async def start_attempt(
    exam_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> AttemptOut:
    exam = await _owned_exam(exam_id, current_user, db)

    # Only one in-progress attempt at a time
    existing = (
        await db.execute(
            select(Attempt).where(
                Attempt.exam_id == exam_id,
                Attempt.user_id == current_user.id,
                Attempt.status == "in_progress",
            )
        )
    ).scalar_one_or_none()
    if existing:
        return AttemptOut.model_validate(existing)

    attempt = Attempt(
        user_id=current_user.id,
        exam_id=exam_id,
        answers={},
        status="in_progress",
    )
    db.add(attempt)
    await db.commit()
    await db.refresh(attempt)
    return AttemptOut.model_validate(attempt)


# ══════════════════════════════════════════════════════════════════════════════
# GET /exams/{exam_id}/attempts
# ══════════════════════════════════════════════════════════════════════════════

@router.get(
    "/{exam_id}/attempts",
    response_model=list[AttemptOut],
    summary="List all attempts for this exam by the current user",
)
async def list_attempts(
    exam_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> list[AttemptOut]:
    await _owned_exam(exam_id, current_user, db)  # ownership check
    rows = list(
        (
            await db.execute(
                select(Attempt)
                .where(
                    Attempt.exam_id == exam_id,
                    Attempt.user_id == current_user.id,
                )
                .order_by(Attempt.started_at.desc())
            )
        ).scalars().all()
    )
    return [AttemptOut.model_validate(a) for a in rows]


# ══════════════════════════════════════════════════════════════════════════════
# GET /exams/{exam_id}/attempts/{attempt_id}
# ══════════════════════════════════════════════════════════════════════════════

@router.get(
    "/{exam_id}/attempts/{attempt_id}",
    response_model=AttemptResult,
    summary="Get attempt detail (with review if submitted/graded)",
)
async def get_attempt(
    exam_id: uuid.UUID,
    attempt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> AttemptResult:
    attempt = await _owned_attempt(attempt_id, exam_id, current_user, db)
    exam = await _owned_exam(exam_id, current_user, db, load_questions=True)

    questions_review = [
        ExamQuestionReview(
            id=eq.id,
            question_id=eq.question_id,
            position=eq.position,
            stem=eq.question.stem,
            question_type=eq.question.question_type,  # type: ignore[arg-type]
            options=eq.question.options,
            difficulty=eq.question.difficulty,
            answer=eq.question.answer,
            explanation=eq.question.explanation,
            citations=eq.question.citations,
        )
        for eq in sorted(exam.exam_questions, key=lambda x: x.position)
    ]

    percentage: float | None = None
    if attempt.score is not None and attempt.total and attempt.total > 0:
        percentage = round(attempt.score / attempt.total * 100, 1)

    return AttemptResult(
        id=attempt.id,
        exam_id=attempt.exam_id,
        user_id=attempt.user_id,
        status=attempt.status,
        score=attempt.score,
        total=attempt.total,
        started_at=attempt.started_at,
        submitted_at=attempt.submitted_at,
        answers=attempt.answers,
        questions=questions_review,
        percentage=percentage,
        per_question_results=attempt.per_question_results or {},
        per_concept_scores=attempt.per_concept_scores or {},
    )


# ══════════════════════════════════════════════════════════════════════════════
# POST /exams/{exam_id}/attempts/{attempt_id}/submit — submit & auto-grade
# ══════════════════════════════════════════════════════════════════════════════

@router.post(
    "/{exam_id}/attempts/{attempt_id}/submit",
    response_model=AttemptResult,
    summary="Submit exam answers and receive auto-graded results (MCQ)",
)
async def submit_attempt(
    exam_id: uuid.UUID,
    attempt_id: uuid.UUID,
    body: AttemptSubmit,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> AttemptResult:
    attempt = await _owned_attempt(attempt_id, exam_id, current_user, db)

    if attempt.status != "in_progress":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Attempt is already '{attempt.status}'.",
        )

    exam = await _owned_exam(exam_id, current_user, db, load_questions=True)

    # Build answer map: question_id → submitted answer
    answer_map: dict[str, str] = {str(a.question_id): a.answer for a in body.answers}

    # ── Phase 8 grading: MCQ exact match + short answer embedding + LLM judge ──
    grading_tasks = []
    for eq in exam.exam_questions:
        q = eq.question
        user_ans = answer_map.get(str(q.id), "")
        grading_tasks.append(
            grade_question(
                question_id=str(q.id),
                stem=q.stem,
                question_type=q.question_type,
                correct_answer=q.answer,
                user_answer=user_ans,
                settings=settings,
            )
        )

    grading_results = await asyncio.gather(*grading_tasks)
    # Compute aggregate scores
    score = sum(r.score for r in grading_results)
    per_q_dict = results_to_dict(list(grading_results))

    # Per-concept aggregation
    concept_pairs = [
        (str(eq.question.concept_id) if eq.question.concept_id else None, r)
        for eq, r in zip(
            sorted(exam.exam_questions, key=lambda x: x.position),
            grading_results,
        )
    ]
    per_concept_dict = compute_per_concept_scores(concept_pairs)

    attempt.answers = answer_map
    attempt.score = score
    attempt.total = len(exam.exam_questions)
    attempt.per_question_results = per_q_dict
    attempt.per_concept_scores = per_concept_dict
    attempt.submitted_at = datetime.now(timezone.utc)
    attempt.status = "graded"

    db.add(attempt)
    await db.commit()
    await db.refresh(attempt)

    # Return full review
    questions_review = [
        ExamQuestionReview(
            id=eq.id,
            question_id=eq.question_id,
            position=eq.position,
            stem=eq.question.stem,
            question_type=eq.question.question_type,  # type: ignore[arg-type]
            options=eq.question.options,
            difficulty=eq.question.difficulty,
            answer=eq.question.answer,
            explanation=eq.question.explanation,
            citations=eq.question.citations,
        )
        for eq in sorted(exam.exam_questions, key=lambda x: x.position)
    ]

    percentage = round(score / len(exam.exam_questions) * 100, 1) if exam.exam_questions else None

    return AttemptResult(
        id=attempt.id,
        exam_id=attempt.exam_id,
        user_id=attempt.user_id,
        status=attempt.status,
        score=attempt.score,
        total=attempt.total,
        started_at=attempt.started_at,
        submitted_at=attempt.submitted_at,
        answers=attempt.answers,
        questions=questions_review,
        percentage=percentage,
        per_question_results=attempt.per_question_results or {},
        per_concept_scores=attempt.per_concept_scores or {},
    )
