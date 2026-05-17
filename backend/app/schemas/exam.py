"""Pydantic schemas for Phase 7 – Exam Engine & Phase 8 – Grading System."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


# ── Nested question view (answers stripped until grading) ─────────────────────

class ExamQuestionOut(BaseModel):
    """Public question view — correct answer is hidden."""
    id: uuid.UUID
    question_id: uuid.UUID
    position: int
    stem: str
    question_type: Literal["mcq", "short_answer"]
    options: dict[str, str] | None   # MCQ only; None for short_answer
    difficulty: str
    concept_id: uuid.UUID | None = None
    concept_name: str | None = None
    source_document_id: uuid.UUID | None = None
    source_document_name: str | None = None
    # answer / explanation intentionally excluded

    model_config = {"from_attributes": True}


class ExamQuestionReview(ExamQuestionOut):
    """Post-submission view that includes the correct answer and explanation."""
    answer: str
    explanation: str
    citations: list[str]


# ── Phase 8 – Grading result schemas ─────────────────────────────────────────

class QuestionGradingResult(BaseModel):
    """Per-question grading outcome returned inside AttemptResult."""
    correct: bool
    score: float
    max_score: float = 1.0
    grading_method: Literal["exact_match", "embedding", "llm_judge"]
    similarity: float | None = None   # cosine sim for short_answer; None for MCQ


class ConceptScore(BaseModel):
    """Aggregate score for one concept."""
    score: float
    total: int
    percentage: float


# ── Exam ──────────────────────────────────────────────────────────────────────

class ExamCreate(BaseModel):
    document_id: uuid.UUID | None = None
    document_ids: list[uuid.UUID] | None = None
    repository_id: uuid.UUID | None = None
    title: str = Field(..., min_length=1, max_length=500)
    description: str | None = None
    total_questions: int = Field(default=10, ge=1, le=100)
    time_limit_minutes: int | None = Field(default=None, ge=1, le=300)
    # difficulty distribution — proportions must sum to ≤ 1.0 (remainder goes to "any")
    easy_fraction: float = Field(default=0.33, ge=0.0, le=1.0)
    medium_fraction: float = Field(default=0.34, ge=0.0, le=1.0)
    hard_fraction: float = Field(default=0.33, ge=0.0, le=1.0)
    # optional filter: restrict to specific concepts
    concept_ids: list[uuid.UUID] | None = None
    # when concept_ids is set: fraction of slots filled from other concepts (hard-biased)
    trick_question_fraction: float = Field(default=0.0, ge=0.0, le=0.5)
    # skip these question IDs (e.g. questions from the attempt just completed)
    exclude_question_ids: list[uuid.UUID] | None = None


class ExamOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    title: str
    description: str | None
    total_questions: int
    time_limit_minutes: int | None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ExamDetail(ExamOut):
    """Full exam with (answer-stripped) questions."""
    questions: list[ExamQuestionOut]


class ExamListResponse(BaseModel):
    total: int
    exams: list[ExamOut]


# ── Attempt ────────────────────────────────────────────────────────────────────

class AttemptStart(BaseModel):
    """Body for POST /exams/{exam_id}/attempts — kick off a new attempt."""
    pass  # exam_id comes from path


class AnswerItem(BaseModel):
    question_id: uuid.UUID
    answer: str = Field(..., min_length=1)


class AttemptSubmit(BaseModel):
    answers: list[AnswerItem]


class AttemptOut(BaseModel):
    id: uuid.UUID
    exam_id: uuid.UUID
    user_id: uuid.UUID
    status: str
    score: float | None
    total: int | None
    started_at: datetime
    submitted_at: datetime | None
    # populated after submission
    answers: dict[str, str]
    # Phase 8 — grading detail
    per_question_results: dict[str, Any] = Field(default_factory=dict)
    per_concept_scores: dict[str, Any] = Field(default_factory=dict)

    model_config = {"from_attributes": True}


class AttemptResult(AttemptOut):
    """Extended result view with per-question review."""
    questions: list[ExamQuestionReview]
    percentage: float | None


class AttemptHistoryItem(BaseModel):
    """An attempt with embedded exam metadata, for the cross-exam history list."""
    id: uuid.UUID
    exam_id: uuid.UUID
    user_id: uuid.UUID
    status: str
    score: float | None
    total: int | None
    started_at: datetime
    submitted_at: datetime | None
    percentage: float | None
    # Exam info
    exam_title: str
    exam_description: str | None
    document_id: uuid.UUID

    model_config = {"from_attributes": True}


class AttemptHistoryResponse(BaseModel):
    total: int
    attempts: list[AttemptHistoryItem]


# ── Exam generation response ───────────────────────────────────────────────────

class ExamGenerateResponse(BaseModel):
    exam: ExamDetail
    message: str


# ── Gap Analysis (post-grading feedback) ──────────────────────────────────────

class QuestionGapItem(BaseModel):
    """Per-question gap breakdown for one missed/partial short-answer."""
    question_id: str
    stem: str
    student_answer: str
    expected_answer: str
    similarity: float | None
    score: float
    covered_keywords: list[str]
    missing_keywords: list[str]
    gap_explanation: str


class ConceptGapAnalysis(BaseModel):
    """All missed short-answer questions grouped under one concept."""
    concept_id: str
    concept_name: str | None
    percentage: float
    questions: list[QuestionGapItem]


class GapAnalysisResponse(BaseModel):
    attempt_id: str
    weak_concepts: list[ConceptGapAnalysis]   # sorted worst-first
    total_short_answer_missed: int
