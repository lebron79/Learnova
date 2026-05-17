"""
Summary, Flashcard, Question models — Phase 6: Study Materials

Tables
──────
  summaries   — LLM-generated chapter summary for a document section
  flashcards  — term/definition cards linked to a concept
  questions   — MCQ / short-answer items with difficulty, explanation, citations
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Summary(Base):
    __tablename__ = "summaries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chapter_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chapter_title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # list[str] — bullet-point key takeaways
    key_points: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    model_used: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    document: Mapped["Document"] = relationship("Document", back_populates="summaries")  # type: ignore[name-defined]

    def __repr__(self) -> str:
        return f"<Summary id={self.id} chapter={self.chapter_index}>"


class Flashcard(Base):
    __tablename__ = "flashcards"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    concept_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    front: Mapped[str] = mapped_column(Text, nullable=False)       # question / term
    back: Mapped[str] = mapped_column(Text, nullable=False)        # answer / definition
    difficulty: Mapped[str] = mapped_column(
        String(20), nullable=False, default="medium"
    )  # easy | medium | hard
    # {"math_content": ["LaTeX..."], "figure_description": "..."} — optional
    figure_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    document: Mapped["Document"] = relationship("Document", back_populates="flashcards")  # type: ignore[name-defined]
    concept: Mapped["Concept | None"] = relationship("Concept")  # type: ignore[name-defined]
    reviews: Mapped[list["FlashcardReview"]] = relationship(
        "FlashcardReview", back_populates="flashcard", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:
        return f"<Flashcard id={self.id} difficulty={self.difficulty}>"


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    concept_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    stem: Mapped[str] = mapped_column(Text, nullable=False)          # the question text
    question_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="mcq"
    )  # mcq | short_answer
    # MCQ: {"A": "...", "B": "...", "C": "...", "D": "..."} — null for short_answer
    options: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # MCQ: "A"/"B"/"C"/"D" — short_answer: full answer text
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    difficulty: Mapped[str] = mapped_column(
        String(20), nullable=False, default="medium"
    )  # easy | medium | hard
    # list[str] — page refs or chunk excerpts that support the question
    citations: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    # Admin-defined acceptable paraphrases for short-answer auto-grading (embedding max)
    grading_aliases: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    grading_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    document: Mapped["Document"] = relationship("Document", back_populates="questions")  # type: ignore[name-defined]
    concept: Mapped["Concept | None"] = relationship("Concept")  # type: ignore[name-defined]

    def __repr__(self) -> str:
        return f"<Question id={self.id} type={self.question_type} difficulty={self.difficulty}>"


class FlashcardReview(Base):
    __tablename__ = "flashcard_reviews"
    __table_args__ = (
        UniqueConstraint("flashcard_id", "reviewer_id", name="uq_flashcard_reviews_flashcard_reviewer"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    flashcard_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("flashcards.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    points_awarded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_points: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    flashcard: Mapped["Flashcard"] = relationship("Flashcard", back_populates="reviews")
    reviewer: Mapped["User"] = relationship("User")  # type: ignore[name-defined]

    def __repr__(self) -> str:
        return (
            f"<FlashcardReview id={self.id} flashcard_id={self.flashcard_id} "
            f"reviewer_id={self.reviewer_id}>"
        )


class FlashcardDeckProgress(Base):
    """Per-user position in a flashcard deck (document + optional difficulty filter)."""

    __tablename__ = "flashcard_deck_progress"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "document_id",
            "difficulty_key",
            name="uq_flashcard_deck_progress_user_doc_diff",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # "" = all difficulties; else easy | medium | hard
    difficulty_key: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    current_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deck_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
