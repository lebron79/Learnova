"""Phase 3 – OCR: add chunk_type to chunks, create figures table

Revision ID: 0003_phase3_ocr
Revises: 0002_documents_chunks
Create Date: 2026-02-22 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_phase3_ocr"
down_revision = "0002_documents_chunks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── chunks: add chunk_type column ──────────────────────────────────────────
    op.add_column(
        "chunks",
        sa.Column(
            "chunk_type",
            sa.String(length=20),
            nullable=False,
            server_default="text",
        ),
    )

    # ── figures table ──────────────────────────────────────────────────────────
    op.create_table(
        "figures",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("figure_index", sa.Integer(), nullable=False),
        sa.Column("image_path", sa.String(length=1000), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("height", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ocr_text", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_figures_document_id", "figures", ["document_id"])


def downgrade() -> None:
    op.drop_index("ix_figures_document_id", table_name="figures")
    op.drop_table("figures")
    op.drop_column("chunks", "chunk_type")
