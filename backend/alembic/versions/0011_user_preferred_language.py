"""Compatibility revision for user preferred language

This revision exists to match databases already stamped with
`0011_user_preferred_language` in local/dev environments.

Revision ID: 0011_user_preferred_language
Revises: 0010_grading_system
"""

from alembic import op

revision = "0011_user_preferred_language"
down_revision = "0010_grading_system"
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
