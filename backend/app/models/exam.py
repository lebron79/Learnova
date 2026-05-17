"""
Exam, ExamQuestion and Attempt models — Phase 7: Exam Engine

Tables
──────
  exams           — a generated exam (blueprint) for a document
  exam_questions  — ordered join table: exam ↔ question
  attempts        — one attempt per user per exam
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Exam(Base):
    __tablename__ = "exams"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_questions: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    time_limit_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # draft | ready
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ready")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # ── relationships ──────────────────────────────────────────────────────────
    document: Mapped["Document"] = relationship("Document", back_populates="exams")  # type: ignore[name-defined]
    exam_questions: Mapped[list[ExamQuestion]] = relationship(
        "ExamQuestion",
        back_populates="exam",
        cascade="all, delete-orphan",
        order_by="ExamQuestion.position",
    )
    attempts: Mapped[list[Attempt]] = relationship(
        "Attempt",
        back_populates="exam",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Exam id={self.id} title={self.title!r} questions={self.total_questions}>"


class ExamQuestion(Base):
    __tablename__ = "exam_questions"
    __table_args__ = (
        UniqueConstraint("exam_id", "question_id", name="uq_exam_question"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    exam_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # ── relationships ──────────────────────────────────────────────────────────
    exam: Mapped[Exam] = relationship("Exam", back_populates="exam_questions")
    question: Mapped["Question"] = relationship("Question")  # type: ignore[name-defined]

    def __repr__(self) -> str:
        return f"<ExamQuestion exam={self.exam_id} pos={self.position}>"


class Attempt(Base):
    __tablename__ = "attempts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    exam_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # {str(question_id): answer_string}
    answers: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Phase 8 — detailed grading results
    # {question_id: {correct, score, max_score, grading_method, similarity}}
    per_question_results: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # {concept_id | "__none__": {score, total, percentage}}
    per_concept_scores: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # in_progress | submitted | graded
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="in_progress")

    # ── relationships ──────────────────────────────────────────────────────────
    exam: Mapped[Exam] = relationship("Exam", back_populates="attempts")

    def __repr__(self) -> str:
        return f"<Attempt id={self.id} exam={self.exam_id} status={self.status}>"
