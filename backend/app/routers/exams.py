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

Grading (submit): MCQ is binary; short answers earn partial points from embedding
similarity (linear map between 0.60 and 0.82 cosine similarity, full credit at ≥ 0.82).
"""

from __future__ import annotations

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
from app.models.repository import Repository
from app.models.study import Question
from app.models.user import User
from app.schemas.exam import (
    AttemptHistoryItem,
    AttemptHistoryResponse,
    AttemptOut,
    AttemptResult,
    AttemptSubmit,
    ConceptGapAnalysis,
    ExamCreate,
    ExamDetail,
    ExamGenerateResponse,
    ExamListResponse,
    ExamOut,
    ExamQuestionOut,
    ExamQuestionReview,
    GapAnalysisResponse,
    QuestionGapItem,
)
from app.services.gap_analyzer import analyze_gaps
from app.services.grader import (
    GradeInput,
    compute_per_concept_scores,
    grade_questions_batch,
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
            selectinload(Exam.exam_questions)
            .selectinload(ExamQuestion.question)
            .selectinload(Question.concept),
            selectinload(Exam.exam_questions)
            .selectinload(ExamQuestion.question)
            .selectinload(Question.document),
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


def _build_mixed_weak_trick_exam(
    full_pool: Sequence[Question],
    weak_concept_ids: set[uuid.UUID],
    exclude_ids: set[uuid.UUID],
    total: int,
    trick_fraction: float,
    easy_fraction: float,
    medium_fraction: float,
    hard_fraction: float,
) -> list[Question]:
    """Remediation exam: mostly weak concepts plus harder questions from other topics."""
    weak_pool = [
        q
        for q in full_pool
        if q.id not in exclude_ids and q.concept_id is not None and q.concept_id in weak_concept_ids
    ]
    trick_pool = [
        q
        for q in full_pool
        if q.id not in exclude_ids
        and (q.concept_id is None or q.concept_id not in weak_concept_ids)
    ]

    if not weak_pool and not trick_pool:
        return []

    frac = min(0.5, max(0.0, trick_fraction))
    n_trick = 0
    if trick_pool and frac > 0:
        n_trick = max(1, round(total * frac))
        n_trick = min(n_trick, len(trick_pool), total)

    n_weak = min(total - n_trick, len(weak_pool)) if weak_pool else 0
    if n_weak + n_trick < total:
        remainder = total - n_weak - n_trick
        if weak_pool and len(weak_pool) > n_weak:
            n_weak = min(len(weak_pool), n_weak + remainder)
        elif trick_pool and len(trick_pool) > n_trick:
            n_trick = min(len(trick_pool), n_trick + remainder)

    chosen: list[Question] = []
    if n_weak > 0:
        chosen.extend(
            _select_questions(weak_pool, n_weak, easy_fraction, medium_fraction, hard_fraction)
        )
    if n_trick > 0:
        # Trick slots: bias toward medium/hard so they are genuinely challenging.
        chosen.extend(_select_questions(trick_pool, n_trick, 0.1, 0.35, 0.55))

    if len(chosen) < total:
        seen = {q.id for q in chosen}
        extras = [q for q in full_pool if q.id not in exclude_ids and q.id not in seen]
        random.shuffle(extras)
        chosen.extend(extras[: total - len(chosen)])

    random.shuffle(chosen)
    return chosen[:total]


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
            concept_id=eq.question.concept_id,
            concept_name=eq.question.concept.name if eq.question.concept else None,
            source_document_id=eq.question.document_id,
            source_document_name=eq.question.document.original_filename if eq.question.document else None,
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
    requested_ids: list[uuid.UUID] = []
    if body.document_ids:
        requested_ids.extend(body.document_ids)
    if body.document_id and body.document_id not in requested_ids:
        requested_ids.append(body.document_id)

    if not requested_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Select at least one course/document for this exam.",
        )

    # Keep input order while removing duplicates.
    seen_ids: set[uuid.UUID] = set()
    selected_doc_ids: list[uuid.UUID] = []
    for did in requested_ids:
        if did not in seen_ids:
            selected_doc_ids.append(did)
            seen_ids.add(did)

    docs = list(
        (
            await db.execute(
                select(Document).where(
                    Document.user_id == current_user.id,
                    Document.id.in_(selected_doc_ids),
                )
            )
        ).scalars().all()
    )
    if len(docs) != len(selected_doc_ids):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or more selected courses were not found.",
        )

    if body.repository_id is not None:
        repo = (
            await db.execute(
                select(Repository).where(
                    Repository.id == body.repository_id,
                    Repository.user_id == current_user.id,
                )
            )
        ).scalar_one_or_none()
        if repo is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")
        bad_doc = next((d for d in docs if d.repository_id != body.repository_id), None)
        if bad_doc is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Selected courses must belong to the chosen repository.",
            )

    # Validate fractions
    if body.easy_fraction + body.medium_fraction + body.hard_fraction > 1.01:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="easy_fraction + medium_fraction + hard_fraction must not exceed 1.0",
        )

    # ── Load question pool ────────────────────────────────────────────────────
    full_pool = list(
        (
            await db.execute(
                select(Question).where(Question.document_id.in_(selected_doc_ids))
            )
        ).scalars().all()
    )
    if not full_pool:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "No questions found for this document. "
                "Open the Questions page and click Generate/Re-generate first."
            ),
        )

    exclude_ids = set(body.exclude_question_ids or [])
    weak_ids = set(body.concept_ids or [])
    use_trick_mix = bool(weak_ids) and body.trick_question_fraction > 0

    if use_trick_mix:
        chosen = _build_mixed_weak_trick_exam(
            full_pool,
            weak_ids,
            exclude_ids,
            body.total_questions,
            body.trick_question_fraction,
            body.easy_fraction,
            body.medium_fraction,
            body.hard_fraction,
        )
        pool_label = "weak + challenge"
    elif weak_ids:
        pool = [q for q in full_pool if q.concept_id in weak_ids and q.id not in exclude_ids]
        chosen = _select_questions(
            pool,
            min(body.total_questions, len(pool)) if pool else 0,
            body.easy_fraction,
            body.medium_fraction,
            body.hard_fraction,
        )
        pool_label = "weak concepts"
    else:
        pool = [q for q in full_pool if q.id not in exclude_ids]
        chosen = _select_questions(
            pool,
            min(body.total_questions, len(pool)),
            body.easy_fraction,
            body.medium_fraction,
            body.hard_fraction,
        )
        pool_label = "full bank"

    if not chosen:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Not enough questions for this review exam. "
                "Generate more questions on the Questions page or lower the question count."
            ),
        )

    actual_total = len(chosen)
    if actual_total < body.total_questions:
        log.warning(
            "Requested %d questions but only %d available — using %d (%s)",
            body.total_questions,
            actual_total,
            actual_total,
            pool_label,
        )

    # ── Persist Exam + ExamQuestions ──────────────────────────────────────────
    exam = Exam(
        user_id=current_user.id,
        document_id=selected_doc_ids[0],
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

    trick_note = ""
    if use_trick_mix:
        n_weak_concepts = len(weak_ids)
        trick_note = (
            f" Includes challenge questions from other topics "
            f"({int(body.trick_question_fraction * 100)}% hard-biased mix)."
        )

    return ExamGenerateResponse(
        exam=_exam_to_detail(exam),
        message=(
            f"Exam '{exam.title}' created with {exam.total_questions} questions "
            f"from {len(selected_doc_ids)} course(s) "
            f"(requested: {body.total_questions}, pool: {pool_label}).{trick_note}"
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
            concept_id=eq.question.concept_id,
            concept_name=eq.question.concept.name if eq.question.concept else None,
            source_document_id=eq.question.document_id,
            source_document_name=eq.question.document.original_filename if eq.question.document else None,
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
    summary="Submit exam answers and receive auto-graded results (MCQ + partial short-answer)",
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

    # ── Phase 8 grading: one embedding batch per submit (fast path) ──
    grade_inputs: list[GradeInput] = []
    for eq in sorted(exam.exam_questions, key=lambda x: x.position):
        q = eq.question
        user_ans = answer_map.get(str(q.id), "")
        raw_aliases = getattr(q, "grading_aliases", None) or []
        aliases = [str(a).strip() for a in raw_aliases if isinstance(a, str) and str(a).strip()]
        grade_inputs.append(
            GradeInput(
                question_id=str(q.id),
                stem=q.stem,
                question_type=q.question_type,
                correct_answer=q.answer,
                user_answer=user_ans,
                grading_aliases=aliases or None,
            )
        )

    grading_results = await grade_questions_batch(grade_inputs, settings=settings)
    # Compute aggregate scores (fractional points on short answers)
    score = round(sum(r.score for r in grading_results), 3)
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
            concept_id=eq.question.concept_id,
            concept_name=eq.question.concept.name if eq.question.concept else None,
            source_document_id=eq.question.document_id,
            source_document_name=eq.question.document.original_filename if eq.question.document else None,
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


# ══════════════════════════════════════════════════════════════════════════════
# POST /exams/{exam_id}/attempts/{attempt_id}/gap-analysis
# ══════════════════════════════════════════════════════════════════════════════

@router.post(
    "/{exam_id}/attempts/{attempt_id}/gap-analysis",
    response_model=GapAnalysisResponse,
    summary="Analyse short-answer knowledge gaps for a graded attempt",
)
async def gap_analysis(
    exam_id: uuid.UUID,
    attempt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> GapAnalysisResponse:
    attempt = await _owned_attempt(attempt_id, exam_id, current_user, db)
    if attempt.status != "graded":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Attempt is not graded yet.",
        )

    exam = await _owned_exam(exam_id, current_user, db, load_questions=True)

    per_q: dict = attempt.per_question_results or {}
    per_c: dict = attempt.per_concept_scores or {}
    answers: dict = attempt.answers or {}

    # Collect short-answer questions where the student did not earn full credit
    llm_inputs: list[dict] = []
    q_meta: dict[str, dict] = {}

    for eq in sorted(exam.exam_questions, key=lambda x: x.position):
        q = eq.question
        if q.question_type != "short_answer":
            continue
        qid = str(q.id)
        qr = per_q.get(qid, {})
        score = float(qr.get("score", 0))
        if score >= 1.0:
            continue

        student_ans = answers.get(qid, "")
        llm_inputs.append({
            "question_id": qid,
            "question": q.stem,
            "expected_answer": q.answer,
            "student_answer": student_ans,
        })
        q_meta[qid] = {
            "stem": q.stem,
            "expected_answer": q.answer,
            "student_answer": student_ans,
            "concept_id": str(q.concept_id) if q.concept_id else "__none__",
            "concept_name": q.concept.name if q.concept else None,
            "similarity": float(qr["similarity"]) if qr.get("similarity") is not None else None,
            "score": score,
        }

    # Single batched LLM call for all missed questions
    gap_items = await analyze_gaps(llm_inputs, settings)
    gap_by_qid: dict[str, dict] = {g["question_id"]: g for g in gap_items}

    # Group by concept
    concept_buckets: dict[str, list[QuestionGapItem]] = {}
    for qid, meta in q_meta.items():
        cid = meta["concept_id"]
        gap = gap_by_qid.get(qid, {})
        item = QuestionGapItem(
            question_id=qid,
            stem=meta["stem"],
            student_answer=meta["student_answer"],
            expected_answer=meta["expected_answer"],
            similarity=meta["similarity"],
            score=meta["score"],
            covered_keywords=gap.get("covered_keywords", []),
            missing_keywords=gap.get("missing_keywords", []),
            gap_explanation=gap.get("gap_explanation", ""),
        )
        concept_buckets.setdefault(cid, []).append(item)

    weak_concepts: list[ConceptGapAnalysis] = []
    for cid, qs in concept_buckets.items():
        c_score = per_c.get(cid, {})
        pct = float(c_score.get("percentage", 0))
        concept_name: str | None = None
        for qid in (qi.question_id for qi in qs):
            concept_name = q_meta[qid].get("concept_name")
            if concept_name:
                break
        weak_concepts.append(ConceptGapAnalysis(
            concept_id=cid,
            concept_name=concept_name,
            percentage=pct,
            questions=qs,
        ))

    weak_concepts.sort(key=lambda c: c.percentage)

    return GapAnalysisResponse(
        attempt_id=str(attempt_id),
        weak_concepts=weak_concepts,
        total_short_answer_missed=len(llm_inputs),
    )
