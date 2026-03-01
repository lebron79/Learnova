"""Phase 7 – Exam Engine

Tables: exams, exam_questions, attempts

Revision ID: 0009_exam_engine
Revises:     0008_flashcard_figure_data
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

# revision identifiers, used by Alembic
revision = "0009_exam_engine"
down_revision = "0008_flashcard_figure_data"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── exams ──────────────────────────────────────────────────────────────────
    op.create_table(
        "exams",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "document_id",
            UUID(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        # total number of questions selected
        sa.Column("total_questions", sa.Integer, nullable=False, default=10),
        # optional countdown (minutes)
        sa.Column("time_limit_minutes", sa.Integer, nullable=True),
        # draft | ready
        sa.Column("status", sa.String(20), nullable=False, default="ready"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    # ── exam_questions (ordered bridge) ───────────────────────────────────────
    op.create_table(
        "exam_questions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "exam_id",
            UUID(as_uuid=True),
            sa.ForeignKey("exams.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "question_id",
            UUID(as_uuid=True),
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer, nullable=False, default=0),
        sa.UniqueConstraint("exam_id", "question_id", name="uq_exam_question"),
    )

    # ── attempts ───────────────────────────────────────────────────────────────
    op.create_table(
        "attempts",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "exam_id",
            UUID(as_uuid=True),
            sa.ForeignKey("exams.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        # {question_id: user_answer_string}
        sa.Column("answers", JSONB, nullable=False, server_default="{}"),
        sa.Column("score", sa.Integer, nullable=True),         # correct answers
        sa.Column("total", sa.Integer, nullable=True),         # total questions graded
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        # in_progress | submitted | graded
        sa.Column("status", sa.String(20), nullable=False, default="in_progress"),
    )


def downgrade() -> None:
    op.drop_table("attempts")
    op.drop_table("exam_questions")
    op.drop_table("exams")
