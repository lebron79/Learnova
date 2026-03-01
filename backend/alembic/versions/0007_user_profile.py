"""Phase 7 – User profile: age, specialite, study_level

Revision ID: 0007_user_profile
Revises: 0006_study_materials
Create Date: 2026-02-28 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "0007_user_profile"
down_revision = "0006_study_materials"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("age", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("specialite", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("study_level", sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "study_level")
    op.drop_column("users", "specialite")
    op.drop_column("users", "age")
