from __future__ import annotations

import asyncio
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pathlib import Path

from sqlalchemy import Date, case, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_superuser
from app.config import settings
from app.database import get_db
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.figure import Figure
from app.models.llm_usage import LlmUsageLog
from app.models.study import Flashcard, FlashcardReview, Question
from app.models.user import User
from app.schemas.admin import (
    AdminFlashcardMetricsResponse,
    AdminFlashcardReviewItem,
    AdminFlashcardReviewListResponse,
    AdminQuestionItem,
    AdminQuestionListResponse,
    AdminQuestionUpdate,
    AdminUserUsageListResponse,
    AdminUserUsageRow,
    AutoReviewDocumentIn,
    AutoReviewDocumentResponse,
    DailyMetric,
    DailyTokenMetric,
    DifficultyMetric,
    AdminDocumentFigureRow,
    DocumentMetric,
    FigureExtractionDiagnosticsResponse,
    FigureExtractionOverview,
    FigurePipelineStatus,
    MonitoringOverviewResponse,
    AutoFlashcardReviewIn,
    FlashcardReviewUpsertIn,
    GradingModelConfigOut,
    GradingModelConfigUpdate,
    QuestionGradingPreviewIn,
    QuestionGradingPreviewOut,
    SimilarityDetailRow,
)
from app.services.admin_auto_reviewer import groq_auto_review_flashcard
from app.services.grader import short_answer_grading_preview
from app.services.grading_settings_store import get_dashboard_config, save_config
from app.services.pipeline_status import probe_pdf_pipeline_status

router = APIRouter(prefix="/admin", tags=["Admin"])


async def _upsert_review_for_admin(
    *,
    db: AsyncSession,
    current_admin: User,
    flashcard: Flashcard,
    points_awarded: int,
    max_points: int,
    is_correct: bool,
    feedback: str | None,
) -> FlashcardReview:
    existing = (
        (
            await db.execute(
                select(FlashcardReview).where(
                    FlashcardReview.flashcard_id == flashcard.id,
                    FlashcardReview.reviewer_id == current_admin.id,
                )
            )
        )
        .scalars()
        .one_or_none()
    )

    if existing is None:
        review = FlashcardReview(
            flashcard_id=flashcard.id,
            reviewer_id=current_admin.id,
            points_awarded=points_awarded,
            max_points=max_points,
            is_correct=is_correct,
            feedback=feedback,
        )
        db.add(review)
    else:
        existing.points_awarded = points_awarded
        existing.max_points = max_points
        existing.is_correct = is_correct
        existing.feedback = feedback
        review = existing

    await db.commit()
    await db.refresh(review)
    return review


@router.get("/flashcards", response_model=AdminFlashcardReviewListResponse)
async def list_flashcards_for_admin_review(
    document_id: uuid.UUID | None = Query(default=None),
    reviewed: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_superuser),
) -> AdminFlashcardReviewListResponse:
    review_join = (
        select(
            Flashcard.id.label("flashcard_id"),
            Document.id.label("document_id"),
            Document.original_filename.label("document_name"),
            Flashcard.concept_id.label("concept_id"),
            Flashcard.difficulty.label("difficulty"),
            Flashcard.front.label("front"),
            Flashcard.back.label("back"),
            FlashcardReview.id.label("review_id"),
            FlashcardReview.points_awarded.label("points_awarded"),
            FlashcardReview.max_points.label("max_points"),
            FlashcardReview.is_correct.label("is_correct"),
            FlashcardReview.feedback.label("feedback"),
            FlashcardReview.updated_at.label("reviewed_at"),
        )
        .join(Document, Document.id == Flashcard.document_id)
        .outerjoin(
            FlashcardReview,
            (FlashcardReview.flashcard_id == Flashcard.id)
            & (FlashcardReview.reviewer_id == current_admin.id),
        )
    )

    if document_id:
        review_join = review_join.where(Document.id == document_id)
    if reviewed is True:
        review_join = review_join.where(FlashcardReview.id.is_not(None))
    if reviewed is False:
        review_join = review_join.where(FlashcardReview.id.is_(None))

    count_stmt = select(func.count()).select_from(review_join.subquery())
    total = int((await db.execute(count_stmt)).scalar_one() or 0)

    rows = (
        (
            await db.execute(
                review_join
                .order_by(Flashcard.created_at.desc())
                .offset(offset)
                .limit(limit)
            )
        )
        .mappings()
        .all()
    )

    return AdminFlashcardReviewListResponse(
        total=total,
        items=[
            AdminFlashcardReviewItem(
                review_id=row["review_id"],
                flashcard_id=row["flashcard_id"],
                document_id=row["document_id"],
                document_name=row["document_name"],
                concept_id=row["concept_id"],
                difficulty=row["difficulty"],
                front=row["front"],
                back=row["back"],
                points_awarded=row["points_awarded"],
                max_points=row["max_points"],
                is_correct=row["is_correct"],
                feedback=row["feedback"],
                reviewed_at=row["reviewed_at"],
            )
            for row in rows
        ],
    )


@router.post("/flashcards/{flashcard_id}/review", response_model=AdminFlashcardReviewItem)
async def upsert_flashcard_review(
    flashcard_id: uuid.UUID,
    body: FlashcardReviewUpsertIn,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_superuser),
) -> AdminFlashcardReviewItem:
    if body.points_awarded > body.max_points:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="points_awarded cannot exceed max_points.",
        )

    card_stmt = (
        select(Flashcard, Document)
        .join(Document, Document.id == Flashcard.document_id)
        .where(Flashcard.id == flashcard_id)
    )
    card_row = (await db.execute(card_stmt)).first()
    if card_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flashcard not found.")

    flashcard, document = card_row

    review = await _upsert_review_for_admin(
        db=db,
        current_admin=current_admin,
        flashcard=flashcard,
        points_awarded=body.points_awarded,
        max_points=body.max_points,
        is_correct=body.is_correct,
        feedback=body.feedback,
    )

    return AdminFlashcardReviewItem(
        review_id=review.id,
        flashcard_id=flashcard.id,
        document_id=document.id,
        document_name=document.original_filename,
        concept_id=flashcard.concept_id,
        difficulty=flashcard.difficulty,
        front=flashcard.front,
        back=flashcard.back,
        points_awarded=review.points_awarded,
        max_points=review.max_points,
        is_correct=review.is_correct,
        feedback=review.feedback,
        reviewed_at=review.updated_at,
    )


@router.post("/flashcards/{flashcard_id}/auto-review", response_model=AdminFlashcardReviewItem)
async def auto_review_flashcard(
    flashcard_id: uuid.UUID,
    body: AutoFlashcardReviewIn,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_superuser),
) -> AdminFlashcardReviewItem:
    card_stmt = (
        select(Flashcard, Document)
        .join(Document, Document.id == Flashcard.document_id)
        .where(Flashcard.id == flashcard_id)
    )
    card_row = (await db.execute(card_stmt)).first()
    if card_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flashcard not found.")

    flashcard, document = card_row

    try:
        auto = await groq_auto_review_flashcard(
            settings=settings,
            front=flashcard.front,
            back=flashcard.back,
            max_points=body.max_points,
        )
    except ValueError as exc:
        detail = str(exc)
        status_code = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if "GROQ_API_KEY" in detail
            else status.HTTP_422_UNPROCESSABLE_ENTITY
        )
        raise HTTPException(
            status_code=status_code,
            detail=detail,
        ) from exc
    except httpx.HTTPStatusError as exc:
        detail = f"Groq API error: {exc.response.status_code}"
        try:
            payload = exc.response.json()
            if isinstance(payload, dict) and payload.get("error"):
                detail = f"Groq API error: {payload.get('error')}"
        except Exception:
            pass
        status_code = (
            status.HTTP_429_TOO_MANY_REQUESTS
            if exc.response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
            else status.HTTP_502_BAD_GATEWAY
        )
        raise HTTPException(
            status_code=status_code,
            detail=detail,
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Automatic review failed: {exc}",
        ) from exc

    review = await _upsert_review_for_admin(
        db=db,
        current_admin=current_admin,
        flashcard=flashcard,
        points_awarded=auto.points_awarded,
        max_points=auto.max_points,
        is_correct=auto.is_correct,
        feedback=auto.feedback,
    )

    return AdminFlashcardReviewItem(
        review_id=review.id,
        flashcard_id=flashcard.id,
        document_id=document.id,
        document_name=document.original_filename,
        concept_id=flashcard.concept_id,
        difficulty=flashcard.difficulty,
        front=flashcard.front,
        back=flashcard.back,
        points_awarded=review.points_awarded,
        max_points=review.max_points,
        is_correct=review.is_correct,
        feedback=review.feedback,
        reviewed_at=review.updated_at,
    )


@router.post("/documents/{document_id}/auto-review", response_model=AutoReviewDocumentResponse)
async def auto_review_document(
    document_id: uuid.UUID,
    body: AutoReviewDocumentIn,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_superuser),
) -> AutoReviewDocumentResponse:
    document_exists = (
        await db.execute(select(Document.id).where(Document.id == document_id))
    ).scalar_one_or_none()
    if document_exists is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    total_in_document = int(
        (
            await db.execute(
                select(func.count(Flashcard.id)).where(Flashcard.document_id == document_id)
            )
        ).scalar_one()
        or 0
    )

    cards_stmt = select(Flashcard).where(Flashcard.document_id == document_id)
    if body.only_pending:
        cards_stmt = cards_stmt.outerjoin(
            FlashcardReview,
            (FlashcardReview.flashcard_id == Flashcard.id)
            & (FlashcardReview.reviewer_id == current_admin.id),
        ).where(FlashcardReview.id.is_(None))

    cards = list((await db.execute(cards_stmt.order_by(Flashcard.created_at.desc()))).scalars().all())
    total_flashcards = len(cards)
    skipped = max(total_in_document - total_flashcards, 0)

    processed = 0
    failed = 0

    for card in cards:
        if processed + failed > 0:
            # Keep batch requests below Groq RPM limits for on-demand tier.
            await asyncio.sleep(2.1)
        try:
            auto = await groq_auto_review_flashcard(
                settings=settings,
                front=card.front,
                back=card.back,
                max_points=body.max_points,
            )
            await _upsert_review_for_admin(
                db=db,
                current_admin=current_admin,
                flashcard=card,
                points_awarded=auto.points_awarded,
                max_points=auto.max_points,
                is_correct=auto.is_correct,
                feedback=auto.feedback,
            )
            processed += 1
        except ValueError as exc:
            detail = str(exc)
            status_code = (
                status.HTTP_503_SERVICE_UNAVAILABLE
                if "GROQ_API_KEY" in detail
                else status.HTTP_422_UNPROCESSABLE_ENTITY
            )
            raise HTTPException(status_code=status_code, detail=detail) from exc
        except httpx.HTTPStatusError as exc:
            detail = f"Groq API error: {exc.response.status_code}"
            try:
                payload = exc.response.json()
                if isinstance(payload, dict) and payload.get("error"):
                    detail = f"Groq API error: {payload.get('error')}"
            except Exception:
                pass
            status_code = (
                status.HTTP_429_TOO_MANY_REQUESTS
                if exc.response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
                else status.HTTP_502_BAD_GATEWAY
            )
            raise HTTPException(status_code=status_code, detail=detail) from exc
        except Exception:
            failed += 1

    return AutoReviewDocumentResponse(
        document_id=document_id,
        total_flashcards=total_in_document,
        processed=processed,
        skipped=skipped,
        failed=failed,
    )


@router.get("/metrics/flashcards", response_model=AdminFlashcardMetricsResponse)
async def get_admin_flashcard_metrics(
    document_id: uuid.UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _current_admin: User = Depends(get_current_superuser),
) -> AdminFlashcardMetricsResponse:
    total_flashcards_stmt = select(func.count(Flashcard.id))
    reviewed_flashcards_stmt = select(func.count(func.distinct(FlashcardReview.flashcard_id))).join(
        Flashcard,
        Flashcard.id == FlashcardReview.flashcard_id,
    )
    reviews_stmt = select(FlashcardReview).join(Flashcard, Flashcard.id == FlashcardReview.flashcard_id)

    if document_id:
        total_flashcards_stmt = total_flashcards_stmt.where(Flashcard.document_id == document_id)
        reviewed_flashcards_stmt = reviewed_flashcards_stmt.where(Flashcard.document_id == document_id)
        reviews_stmt = reviews_stmt.where(Flashcard.document_id == document_id)

    total_flashcards = int((await db.execute(total_flashcards_stmt)).scalar_one() or 0)
    reviewed_flashcards = int((await db.execute(reviewed_flashcards_stmt)).scalar_one() or 0)

    reviews = list((await db.execute(reviews_stmt)).scalars().all())
    total_reviews = len(reviews)
    correct_reviews = sum(1 for r in reviews if r.is_correct)

    if total_reviews:
        avg_points = round(sum(r.points_awarded for r in reviews) / total_reviews, 2)
        avg_points_percent = round(
            sum((r.points_awarded / r.max_points) * 100 for r in reviews if r.max_points > 0) / total_reviews,
            2,
        )
        accuracy = round((correct_reviews / total_reviews) * 100, 2)
    else:
        avg_points = 0.0
        avg_points_percent = 0.0
        accuracy = 0.0

    diff_stmt = (
        select(
            Flashcard.difficulty,
            func.count(FlashcardReview.id),
            func.sum(case((FlashcardReview.is_correct.is_(True), 1), else_=0)),
            func.avg(FlashcardReview.points_awarded),
        )
        .join(Flashcard, Flashcard.id == FlashcardReview.flashcard_id)
    )
    if document_id:
        diff_stmt = diff_stmt.where(Flashcard.document_id == document_id)
    diff_stmt = diff_stmt.group_by(Flashcard.difficulty).order_by(Flashcard.difficulty)

    diff_rows = (
        (
            await db.execute(diff_stmt)
        )
        .all()
    )

    difficulty_breakdown: list[DifficultyMetric] = []
    for difficulty, reviewed_count, correct_count, avg in diff_rows:
        reviewed_count = int(reviewed_count or 0)
        correct_count = int(correct_count or 0)
        difficulty_breakdown.append(
            DifficultyMetric(
                difficulty=str(difficulty),
                reviewed_count=reviewed_count,
                correct_count=correct_count,
                accuracy=round((correct_count / reviewed_count) * 100, 2) if reviewed_count else 0.0,
                avg_points=round(float(avg or 0.0), 2),
            )
        )

    doc_stmt = (
        select(
            Document.id,
            Document.original_filename,
            func.count(FlashcardReview.id),
            func.sum(case((FlashcardReview.is_correct.is_(True), 1), else_=0)),
            func.avg(FlashcardReview.points_awarded),
        )
        .join(Flashcard, Flashcard.document_id == Document.id)
        .join(FlashcardReview, FlashcardReview.flashcard_id == Flashcard.id)
    )
    if document_id:
        doc_stmt = doc_stmt.where(Document.id == document_id)
    doc_stmt = (
        doc_stmt
        .group_by(Document.id, Document.original_filename)
        .order_by(func.count(FlashcardReview.id).desc())
        .limit(12)
    )

    doc_rows = (
        (
            await db.execute(doc_stmt)
        )
        .all()
    )

    document_breakdown: list[DocumentMetric] = []
    for doc_id, doc_name, reviewed_count, correct_count, avg in doc_rows:
        reviewed_count = int(reviewed_count or 0)
        correct_count = int(correct_count or 0)
        document_breakdown.append(
            DocumentMetric(
                document_id=doc_id,
                document_name=doc_name,
                reviewed_count=reviewed_count,
                correct_count=correct_count,
                accuracy=round((correct_count / reviewed_count) * 100, 2) if reviewed_count else 0.0,
                avg_points=round(float(avg or 0.0), 2),
            )
        )

    daily_map: dict = defaultdict(lambda: {"reviewed": 0, "correct": 0, "points": 0.0})
    for r in reviews:
        day_key = r.created_at.date()
        daily_map[day_key]["reviewed"] += 1
        daily_map[day_key]["correct"] += 1 if r.is_correct else 0
        daily_map[day_key]["points"] += float(r.points_awarded)

    daily_breakdown = [
        DailyMetric(
            day=day,
            reviewed_count=vals["reviewed"],
            correct_count=vals["correct"],
            accuracy=round((vals["correct"] / vals["reviewed"]) * 100, 2) if vals["reviewed"] else 0.0,
            avg_points=round((vals["points"] / vals["reviewed"]), 2) if vals["reviewed"] else 0.0,
        )
        for day, vals in sorted(daily_map.items(), key=lambda x: x[0])
    ]

    pending = max(total_flashcards - reviewed_flashcards, 0)

    return AdminFlashcardMetricsResponse(
        total_flashcards=total_flashcards,
        reviewed_flashcards=reviewed_flashcards,
        pending_flashcards=pending,
        total_reviews=total_reviews,
        correct_reviews=correct_reviews,
        accuracy=accuracy,
        avg_points=avg_points,
        avg_points_percent=avg_points_percent,
        difficulty_breakdown=difficulty_breakdown,
        document_breakdown=document_breakdown,
        daily_breakdown=daily_breakdown,
    )


# ── Exam questions (grading QA) ───────────────────────────────────────────────


@router.get("/questions", response_model=AdminQuestionListResponse)
async def list_questions_for_admin(
    document_id: uuid.UUID = Query(..., description="Course / document to inspect"),
    question_type: str | None = Query(None, description="Filter: mcq | short_answer"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _current_admin: User = Depends(get_current_superuser),
) -> AdminQuestionListResponse:
    doc = (
        await db.execute(select(Document).where(Document.id == document_id))
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    count_stmt = select(func.count(Question.id)).where(Question.document_id == document_id)
    list_stmt = select(Question).where(Question.document_id == document_id)
    if question_type:
        count_stmt = count_stmt.where(Question.question_type == question_type)
        list_stmt = list_stmt.where(Question.question_type == question_type)

    total = int((await db.execute(count_stmt)).scalar_one() or 0)

    rows = list(
        (
            await db.execute(
                list_stmt.order_by(Question.difficulty, Question.created_at).offset(offset).limit(limit)
            )
        ).scalars().all()
    )

    items = [
        AdminQuestionItem(
            id=q.id,
            document_id=q.document_id,
            document_name=doc.original_filename,
            concept_id=q.concept_id,
            stem=q.stem,
            question_type=q.question_type,
            options=q.options,
            answer=q.answer,
            explanation=q.explanation,
            difficulty=q.difficulty,
            citations=list(q.citations or []),
            grading_aliases=list(q.grading_aliases or []) if isinstance(q.grading_aliases, list) else [],
            grading_verified=bool(q.grading_verified),
            created_at=q.created_at,
        )
        for q in rows
    ]
    return AdminQuestionListResponse(total=total, items=items)


@router.patch("/questions/{question_id}", response_model=AdminQuestionItem)
async def admin_update_question_grading_fields(
    question_id: uuid.UUID,
    body: AdminQuestionUpdate,
    db: AsyncSession = Depends(get_db),
    _current_admin: User = Depends(get_current_superuser),
) -> AdminQuestionItem:
    q = (
        await db.execute(
            select(Question).where(Question.id == question_id)
        )
    ).scalar_one_or_none()
    if q is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found.")

    cleaned = [str(a).strip() for a in body.grading_aliases if isinstance(a, str) and str(a).strip()]
    q.grading_aliases = cleaned
    q.grading_verified = body.grading_verified
    await db.commit()
    await db.refresh(q)

    doc = (
        await db.execute(select(Document).where(Document.id == q.document_id))
    ).scalar_one()

    return AdminQuestionItem(
        id=q.id,
        document_id=q.document_id,
        document_name=doc.original_filename,
        concept_id=q.concept_id,
        stem=q.stem,
        question_type=q.question_type,
        options=q.options,
        answer=q.answer,
        explanation=q.explanation,
        difficulty=q.difficulty,
        citations=list(q.citations or []),
        grading_aliases=list(q.grading_aliases or []) if isinstance(q.grading_aliases, list) else [],
        grading_verified=bool(q.grading_verified),
        created_at=q.created_at,
    )


@router.get(
    "/grading-model",
    response_model=GradingModelConfigOut,
    summary="Learnova Grading Model v1 — active thresholds and blend settings",
)
async def get_grading_model_config(
    _admin: User = Depends(get_current_superuser),
) -> GradingModelConfigOut:
    return GradingModelConfigOut(**get_dashboard_config())


@router.put(
    "/grading-model",
    response_model=GradingModelConfigOut,
    summary="Update persisted grading model settings (admin dashboard)",
)
async def update_grading_model_config(
    body: GradingModelConfigUpdate,
    _admin: User = Depends(get_current_superuser),
) -> GradingModelConfigOut:
    try:
        saved = save_config(
            borderline_low=body.borderline_low,
            full_credit=body.full_credit,
            cross_encoder_enabled=body.cross_encoder_enabled,
            cross_encoder_weight=body.cross_encoder_weight,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return GradingModelConfigOut(**saved)


@router.post(
    "/questions/{question_id}/grading-preview",
    response_model=QuestionGradingPreviewOut,
    summary="Diagnostic: how auto-grading would score a sample answer",
)
async def admin_question_grading_preview(
    question_id: uuid.UUID,
    body: QuestionGradingPreviewIn,
    db: AsyncSession = Depends(get_db),
    _current_admin: User = Depends(get_current_superuser),
) -> QuestionGradingPreviewOut:
    q = (
        await db.execute(
            select(Question).where(Question.id == question_id)
        )
    ).scalar_one_or_none()
    if q is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found.")

    if q.question_type == "mcq":
        u = body.sample_student_answer.strip().upper()
        a = (q.answer or "").strip().upper()
        ok = u == a
        return QuestionGradingPreviewOut(
            sample_student_answer=body.sample_student_answer,
            best_cosine_similarity=0.0,
            points_if_graded_now=1.0 if ok else 0.0,
            thresholds={"mode": "exact_match"},
            per_reference=[],
            notes=[
                "MCQ grading compares the submitted key to the stored answer (case-insensitive).",
                "Embeddings and aliases are not used.",
            ],
        )

    aliases = list(q.grading_aliases or []) if isinstance(q.grading_aliases, list) else []
    raw = await short_answer_grading_preview(
        body.sample_student_answer,
        q.answer or "",
        [str(x) for x in aliases if isinstance(x, str)],
        stem=q.stem or "",
        settings=settings,
    )
    return QuestionGradingPreviewOut(
        sample_student_answer=raw["sample_student_answer"],
        best_cosine_similarity=raw["best_cosine_similarity"],
        best_combined_similarity=raw.get("best_combined_similarity"),
        best_cross_encoder_similarity=raw.get("best_cross_encoder_similarity"),
        grading_model_version=raw.get("grading_model_version"),
        points_if_graded_now=raw["points_if_graded_now"],
        thresholds=raw["thresholds"],
        per_reference=[SimilarityDetailRow(**row) for row in raw["per_reference"]],
        notes=raw["notes"],
    )


def _ocr_len_expr():
    return func.length(func.trim(func.coalesce(Figure.ocr_text, "")))


def _figure_health_label(
    *,
    status: str,
    page_count: int,
    figure_count: int,
    figures_with_ocr: int,
    figures_missing_path: int,
    figures_file_missing: int,
    error_message: str | None,
) -> tuple[str, str]:
    if status == "error":
        return "ingestion_error", error_message or "PDF ingestion failed — see error message."
    if status in ("processing", "pending"):
        return "processing", "Document still processing — figures appear after status is ready."
    if status == "ready" and page_count > 0 and figure_count == 0:
        return (
            "ready_no_figures",
            "Ready but 0 figures stored. Likely Surya/bitmap extraction found nothing "
            "(vector-only PDF or models unavailable). Re-upload after checking backend logs.",
        )
    if figure_count > 0 and figures_file_missing > 0:
        return (
            "missing_files",
            f"{figures_file_missing} figure(s) have no image file on disk (DB row exists).",
        )
    if figure_count > 0 and figures_missing_path > 0:
        return (
            "missing_path",
            f"{figures_missing_path} figure(s) missing image_path in database.",
        )
    if figure_count > 0 and figures_with_ocr == 0:
        return (
            "no_ocr",
            "Figures saved on disk but figure OCR is empty (PaddleOCR/Tesseract not installed). "
            "Chunks=0 is expected. Flashcards can still attach images by page match after re-generate; "
            "install OCR and re-upload for better linking and search.",
        )
    if figure_count > 0:
        return "ok", f"{figure_count} figure(s) extracted; {figures_with_ocr} with usable OCR."
    return "unknown", "No figures and document is not in a ready state."


@router.get(
    "/monitoring/figures",
    response_model=FigureExtractionDiagnosticsResponse,
    summary="Per-document figure extraction stats for admin debugging",
)
async def figure_extraction_diagnostics(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_superuser),
) -> FigureExtractionDiagnosticsResponse:
    ocr_len = _ocr_len_expr()

    total_figures = int(await db.scalar(select(func.count()).select_from(Figure)) or 0)
    figures_with_ocr = int(
        await db.scalar(select(func.count()).select_from(Figure).where(ocr_len >= 10)) or 0
    )
    figures_missing_path = int(
        await db.scalar(
            select(func.count())
            .select_from(Figure)
            .where(or_(Figure.image_path == "", Figure.image_path.is_(None)))
        )
        or 0
    )
    total_figure_chunks = int(
        await db.scalar(
            select(func.count()).select_from(Chunk).where(Chunk.chunk_type == "figure")
        )
        or 0
    )

    total_documents = int(await db.scalar(select(func.count()).select_from(Document)) or 0)
    documents_ready = int(
        await db.scalar(select(func.count()).select_from(Document).where(Document.status == "ready"))
        or 0
    )
    documents_processing = int(
        await db.scalar(
            select(func.count()).select_from(Document).where(
                Document.status.in_(("processing", "pending"))
            )
        )
        or 0
    )
    documents_error = int(
        await db.scalar(select(func.count()).select_from(Document).where(Document.status == "error"))
        or 0
    )

    fig_stats_sq = (
        select(
            Figure.document_id.label("document_id"),
            func.count().label("figure_count"),
            func.coalesce(
                func.sum(case((ocr_len >= 10, 1), else_=0)), 0
            ).label("figures_with_ocr"),
            func.coalesce(
                func.sum(
                    case(
                        (or_(Figure.image_path == "", Figure.image_path.is_(None)), 1),
                        else_=0,
                    )
                ),
                0,
            ).label("figures_missing_path"),
        )
        .group_by(Figure.document_id)
    ).subquery()

    chunk_stats_sq = (
        select(
            Chunk.document_id.label("document_id"),
            func.count().label("figure_chunk_count"),
        )
        .where(Chunk.chunk_type == "figure")
        .group_by(Chunk.document_id)
    ).subquery()

    rows = (
        await db.execute(
            select(
                Document,
                User.email,
                func.coalesce(fig_stats_sq.c.figure_count, 0),
                func.coalesce(fig_stats_sq.c.figures_with_ocr, 0),
                func.coalesce(fig_stats_sq.c.figures_missing_path, 0),
                func.coalesce(chunk_stats_sq.c.figure_chunk_count, 0),
            )
            .join(User, Document.user_id == User.id)
            .outerjoin(fig_stats_sq, Document.id == fig_stats_sq.c.document_id)
            .outerjoin(chunk_stats_sq, Document.id == chunk_stats_sq.c.document_id)
            .order_by(Document.created_at.desc())
        )
    ).all()

    paths_by_doc: dict[uuid.UUID, list[str]] = defaultdict(list)
    for doc_id, image_path in (
        await db.execute(select(Figure.document_id, Figure.image_path))
    ).all():
        paths_by_doc[doc_id].append(image_path or "")

    documents_ready_zero_figures = 0
    figures_file_missing_on_disk = 0
    doc_rows: list[AdminDocumentFigureRow] = []

    for doc, email, fig_count, with_ocr, missing_path, fig_chunks in rows:
        fig_count_i = int(fig_count)
        with_ocr_i = int(with_ocr)
        missing_path_i = int(missing_path)
        fig_chunks_i = int(fig_chunks)
        without_ocr_i = max(0, fig_count_i - with_ocr_i)

        file_missing = 0
        for p in paths_by_doc.get(doc.id, []):
            path_str = p.strip()
            if not path_str or not Path(path_str).is_file():
                file_missing += 1
        figures_file_missing_on_disk += file_missing

        if doc.status == "ready" and fig_count_i == 0:
            documents_ready_zero_figures += 1

        health, hint = _figure_health_label(
            status=doc.status,
            page_count=doc.page_count,
            figure_count=fig_count_i,
            figures_with_ocr=with_ocr_i,
            figures_missing_path=missing_path_i,
            figures_file_missing=file_missing,
            error_message=doc.error_message,
        )

        doc_rows.append(
            AdminDocumentFigureRow(
                document_id=doc.id,
                original_filename=doc.original_filename,
                owner_email=email,
                status=doc.status,
                page_count=doc.page_count,
                figure_count=fig_count_i,
                figure_chunk_count=fig_chunks_i,
                figures_with_ocr=with_ocr_i,
                figures_without_ocr=without_ocr_i,
                figures_missing_image_path=missing_path_i,
                figures_file_missing_on_disk=file_missing,
                health=health,
                diagnostic_hint=hint,
                error_message=doc.error_message,
                created_at=doc.created_at,
                updated_at=doc.updated_at,
            )
        )

    overview = FigureExtractionOverview(
        total_documents=total_documents,
        documents_ready=documents_ready,
        documents_processing=documents_processing,
        documents_error=documents_error,
        documents_ready_zero_figures=documents_ready_zero_figures,
        total_figures=total_figures,
        total_figure_chunks=total_figure_chunks,
        figures_with_ocr=figures_with_ocr,
        figures_without_ocr=max(0, total_figures - figures_with_ocr),
        figures_missing_image_path=figures_missing_path,
        figures_file_missing_on_disk=figures_file_missing_on_disk,
    )

    pipeline_raw = probe_pdf_pipeline_status()
    pipeline = FigurePipelineStatus(**pipeline_raw)

    return FigureExtractionDiagnosticsResponse(
        pipeline=pipeline,
        overview=overview,
        documents=doc_rows,
    )


@router.get(
    "/monitoring/overview",
    response_model=MonitoringOverviewResponse,
    summary="Site-wide users + LLM usage aggregates",
)
async def monitoring_overview(
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_superuser),
) -> MonitoringOverviewResponse:
    total_users = int(await db.scalar(select(func.count()).select_from(User)) or 0)
    active_users = int(
        await db.scalar(select(func.count()).select_from(User).where(User.is_active.is_(True))) or 0
    )

    total_llm_calls = int(await db.scalar(select(func.count()).select_from(LlmUsageLog)) or 0)
    total_prompt_tokens = int(
        await db.scalar(select(func.coalesce(func.sum(LlmUsageLog.prompt_tokens), 0))) or 0
    )
    total_completion_tokens = int(
        await db.scalar(select(func.coalesce(func.sum(LlmUsageLog.completion_tokens), 0))) or 0
    )
    total_tokens = int(
        await db.scalar(select(func.coalesce(func.sum(LlmUsageLog.total_tokens), 0))) or 0
    )

    since_30 = datetime.now(timezone.utc) - timedelta(days=30)
    tokens_last_30_days = int(
        await db.scalar(
            select(func.coalesce(func.sum(LlmUsageLog.total_tokens), 0)).where(
                LlmUsageLog.created_at >= since_30
            )
        )
        or 0
    )
    calls_last_30_days = int(
        await db.scalar(
            select(func.count())
            .select_from(LlmUsageLog)
            .where(LlmUsageLog.created_at >= since_30)
        )
        or 0
    )

    op_rows = (
        (
            await db.execute(
                select(LlmUsageLog.operation, func.count())
                .group_by(LlmUsageLog.operation)
                .order_by(LlmUsageLog.operation)
            )
        )
        .all()
    )
    by_operation = {str(r[0]): int(r[1]) for r in op_rows}

    today = datetime.now(timezone.utc).date()
    day_start_range = today - timedelta(days=13)
    range_start_dt = datetime.combine(day_start_range, datetime.min.time(), tzinfo=timezone.utc)
    daily_rows = (
        (
            await db.execute(
                select(
                    cast(LlmUsageLog.created_at, Date).label("day"),
                    func.count().label("calls"),
                    func.coalesce(func.sum(LlmUsageLog.total_tokens), 0).label("tokens"),
                )
                .where(LlmUsageLog.created_at >= range_start_dt)
                .group_by(cast(LlmUsageLog.created_at, Date))
                .order_by(cast(LlmUsageLog.created_at, Date))
            )
        )
        .all()
    )
    daily_map: dict = {}
    for r in daily_rows:
        day_key = r[0]
        if hasattr(day_key, "date") and callable(day_key.date):
            day_key = day_key.date()
        daily_map[day_key] = (int(r[1]), int(r[2]))
    daily_tokens: list[DailyTokenMetric] = []
    for i in range(14):
        d = day_start_range + timedelta(days=i)
        calls, tok = daily_map.get(d, (0, 0))
        daily_tokens.append(DailyTokenMetric(day=d, calls=calls, total_tokens=tok))

    return MonitoringOverviewResponse(
        total_users=total_users,
        active_users=active_users,
        total_llm_calls=total_llm_calls,
        total_prompt_tokens=total_prompt_tokens,
        total_completion_tokens=total_completion_tokens,
        total_tokens=total_tokens,
        tokens_last_30_days=tokens_last_30_days,
        calls_last_30_days=calls_last_30_days,
        by_operation=by_operation,
        daily_tokens=daily_tokens,
    )


@router.get(
    "/monitoring/users",
    response_model=AdminUserUsageListResponse,
    summary="Paginated user list with cumulative LLM usage",
)
async def monitoring_users(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _admin: User = Depends(get_current_superuser),
) -> AdminUserUsageListResponse:
    total_users = int(await db.scalar(select(func.count()).select_from(User)) or 0)

    usage_sq = (
        select(
            LlmUsageLog.user_id.label("uid"),
            func.count().label("calls"),
            func.coalesce(func.sum(LlmUsageLog.total_tokens), 0).label("tokens"),
        )
        .group_by(LlmUsageLog.user_id)
    ).subquery()

    rows = (
        (
            await db.execute(
                select(User, usage_sq.c.calls, usage_sq.c.tokens)
                .outerjoin(usage_sq, User.id == usage_sq.c.uid)
                .order_by(User.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .all()
    )

    items: list[AdminUserUsageRow] = []
    for row in rows:
        u = row[0]
        calls = int(row[1] or 0)
        tokens = int(row[2] or 0)
        items.append(
            AdminUserUsageRow(
                user_id=u.id,
                email=u.email,
                username=u.username,
                is_active=bool(u.is_active),
                created_at=u.created_at,
                llm_calls_total=calls,
                llm_tokens_total=tokens,
            )
        )

    return AdminUserUsageListResponse(
        total_users=total_users,
        offset=offset,
        limit=limit,
        items=items,
    )
