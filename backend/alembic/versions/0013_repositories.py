"""Repositories for grouping uploaded documents

Revision ID: 0013_repositories
Revises: 0012_canonical_topics
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0013_repositories"
down_revision = "0012_canonical_topics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "repositories",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "name", name="uq_repositories_user_name"),
    )
    op.create_index("ix_repositories_user_id", "repositories", ["user_id"])

    op.add_column(
        "documents",
        sa.Column("repository_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index("ix_documents_repository_id", "documents", ["repository_id"])
    op.create_foreign_key(
        "fk_documents_repository_id",
        "documents",
        "repositories",
        ["repository_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_documents_repository_id", "documents", type_="foreignkey")
    op.drop_index("ix_documents_repository_id", table_name="documents")
    op.drop_column("documents", "repository_id")

    op.drop_index("ix_repositories_user_id", table_name="repositories")
    op.drop_table("repositories")
