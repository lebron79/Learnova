"""Phase 4 – Embeddings: add float8[] embedding column to chunks

Stores embedding vectors as native PostgreSQL float8[] arrays.
Python-side cosine similarity search (numpy dot product) is used at query time.
No extensions required — production can switch to pgvector by adding the extension
and changing the column type to vector(768) with a GIN/HNSW index.

Revision ID: 0004_embeddings
Revises: 0003_phase3_ocr
Create Date: 2026-02-22 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004_embeddings"
down_revision = "0003_phase3_ocr"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Native PostgreSQL float8[] — no extension required
    op.add_column(
        "chunks",
        sa.Column(
            "embedding",
            postgresql.ARRAY(sa.Float(precision=53)),  # float8
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("chunks", "embedding")
