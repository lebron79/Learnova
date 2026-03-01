"""Phase 8 – Grading System

Adds per-question and per-concept grading columns to the attempts table.

  per_question_results  JSONB — {question_id: {correct, score, max_score, grading_method, similarity}}
  per_concept_scores    JSONB — {concept_id | "__none__": {score, total, percentage}}

Revision ID: 0010_grading_system
Revises:     0009_exam_engine
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

# revision identifiers, used by Alembic
revision = "0010_grading_system"
down_revision = "0009_exam_engine"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "attempts",
        sa.Column(
            "per_question_results",
            JSONB,
            nullable=False,
            server_default="{}",
        ),
    )
    op.add_column(
        "attempts",
        sa.Column(
            "per_concept_scores",
            JSONB,
            nullable=False,
            server_default="{}",
        ),
    )


def downgrade() -> None:
    op.drop_column("attempts", "per_concept_scores")
    op.drop_column("attempts", "per_question_results")
