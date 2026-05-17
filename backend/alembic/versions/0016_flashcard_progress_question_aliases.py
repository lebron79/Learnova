"""Flashcard deck progress per user + question grading aliases for admin.

Revision ID: 0016_fc_deck_qaliases (max 32 chars for alembic_version)
Revises: 0015_attempts_score_float
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0016_fc_deck_qaliases"
down_revision = "0015_attempts_score_float"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "flashcard_deck_progress",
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
        sa.Column(
            "difficulty_key",
            sa.String(32),
            nullable=False,
            server_default="",
        ),
        sa.Column("current_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deck_total", sa.Integer(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "user_id",
            "document_id",
            "difficulty_key",
            name="uq_flashcard_deck_progress_user_doc_diff",
        ),
    )

    op.add_column(
        "questions",
        sa.Column("grading_aliases", JSONB, nullable=False, server_default="[]"),
    )
    op.add_column(
        "questions",
        sa.Column(
            "grading_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    op.drop_column("questions", "grading_verified")
    op.drop_column("questions", "grading_aliases")
    op.drop_table("flashcard_deck_progress")
