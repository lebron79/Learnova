"""Phase 11 – User avatar URL

Revision ID: 0011_user_avatar
Revises: 0011_user_preferred_language
"""

from alembic import op
import sqlalchemy as sa

revision = "0011_user_avatar"
down_revision = "0011_user_preferred_language"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("avatar_url", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "avatar_url")
