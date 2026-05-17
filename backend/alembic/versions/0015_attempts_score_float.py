"""Allow fractional exam scores (partial credit on short answers).

Revision ID: 0015_attempts_score_float
Revises: 0014_flashcard_reviews_metrics
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0015_attempts_score_float"
down_revision = "0014_flashcard_reviews_metrics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "attempts",
        "score",
        existing_type=sa.Integer(),
        type_=sa.Float(),
        existing_nullable=True,
        postgresql_using="score::double precision",
    )


def downgrade() -> None:
    op.alter_column(
        "attempts",
        "score",
        existing_type=sa.Float(),
        type_=sa.Integer(),
        existing_nullable=True,
        postgresql_using="ROUND(score)::integer",
    )
