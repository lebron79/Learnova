"""Pydantic schemas for Phase 6 – Study Materials."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


# ── Summary ────────────────────────────────────────────────────────────────────

class SummaryOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    chapter_index: int
    chapter_title: str | None
    content: str
    key_points: list[str]
    model_used: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Flashcard ──────────────────────────────────────────────────────────────────

Difficulty = Literal["easy", "medium", "hard"]


class FlashcardOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    concept_id: uuid.UUID | None
    front: str
    back: str
    difficulty: Difficulty
    # Optional: {"math_content": ["LaTeX…"], "figure_description": "…"}
    figure_data: dict[str, Any] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Question ───────────────────────────────────────────────────────────────────

QuestionType = Literal["mcq", "short_answer"]


class QuestionOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    concept_id: uuid.UUID | None
    stem: str
    question_type: QuestionType
    options: dict[str, str] | None     # {"A":…,"B":…,"C":…,"D":…} or null
    answer: str
    explanation: str
    difficulty: Difficulty
    citations: list[str]
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Generation response ────────────────────────────────────────────────────────

class GenerationResponse(BaseModel):
    document_id: uuid.UUID
    summaries_created: int
    flashcards_created: int
    questions_created: int
    model_used: str
    message: str


# ── List responses with meta ───────────────────────────────────────────────────

class SummaryListResponse(BaseModel):
    document_id: uuid.UUID
    total: int
    summaries: list[SummaryOut]


class FlashcardListResponse(BaseModel):
    document_id: uuid.UUID
    total: int
    flashcards: list[FlashcardOut]


class QuestionListResponse(BaseModel):
    document_id: uuid.UUID
    total: int
    questions: list[QuestionOut]


# ── Flashcard deck progress (resume / start over) ─────────────────────────────

class FlashcardProgressOut(BaseModel):
    document_id: uuid.UUID
    difficulty_key: str
    current_index: int
    deck_total: int | None
    updated_at: datetime | None = None


class FlashcardProgressUpsert(BaseModel):
    """Persist deck position; difficulty_key must match the flashcard list filter (\"\" for all)."""

    difficulty_key: str = ""
    current_index: int = Field(ge=0)
    deck_total: int | None = Field(default=None, ge=0)
