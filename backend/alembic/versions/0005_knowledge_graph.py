"""Phase 5 – Knowledge Graph: concepts, concept_edges, concept_chunks tables

Revision ID: 0005_knowledge_graph
Revises: 0004_embeddings
Create Date: 2026-02-22 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0005_knowledge_graph"
down_revision = "0004_embeddings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── concepts ───────────────────────────────────────────────────────────────
    op.create_table(
        "concepts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "embedding",
            postgresql.ARRAY(sa.Float(precision=53)),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_concepts_document_id", "concepts", ["document_id"])
    op.create_index("ix_concepts_name", "concepts", ["name"])

    # ── concept_edges ──────────────────────────────────────────────────────────
    op.create_table(
        "concept_edges",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("edge_type", sa.String(length=50), nullable=False),
        sa.Column(
            "weight",
            sa.Float(precision=53),
            nullable=False,
            server_default="1.0",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["source_id"], ["concepts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_id"], ["concepts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "target_id", "edge_type", name="uq_concept_edge"),
    )
    op.create_index("ix_concept_edges_source_id", "concept_edges", ["source_id"])
    op.create_index("ix_concept_edges_target_id", "concept_edges", ["target_id"])

    # ── concept_chunks ─────────────────────────────────────────────────────────
    op.create_table(
        "concept_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("concept_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chunk_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["concept_id"], ["concepts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chunk_id"], ["chunks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("concept_id", "chunk_id", name="uq_concept_chunk"),
    )
    op.create_index("ix_concept_chunks_concept_id", "concept_chunks", ["concept_id"])
    op.create_index("ix_concept_chunks_chunk_id", "concept_chunks", ["chunk_id"])


def downgrade() -> None:
    op.drop_index("ix_concept_chunks_chunk_id", table_name="concept_chunks")
    op.drop_index("ix_concept_chunks_concept_id", table_name="concept_chunks")
    op.drop_table("concept_chunks")

    op.drop_index("ix_concept_edges_target_id", table_name="concept_edges")
    op.drop_index("ix_concept_edges_source_id", table_name="concept_edges")
    op.drop_table("concept_edges")

    op.drop_index("ix_concepts_name", table_name="concepts")
    op.drop_index("ix_concepts_document_id", table_name="concepts")
    op.drop_table("concepts")
