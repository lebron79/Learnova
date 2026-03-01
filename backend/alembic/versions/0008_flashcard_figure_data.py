"""Phase 8 – Flashcard figure_data: store math expressions & figure descriptions

Revision ID: 0008_flashcard_figure_data
Revises: 0007_user_profile
Create Date: 2026-02-28 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0008_flashcard_figure_data"
down_revision = "0007_user_profile"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "flashcards",
        sa.Column(
            "figure_data",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("flashcards", "figure_data")
