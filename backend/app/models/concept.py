"""
Concept, ConceptEdge and ConceptChunk models — Phase 5: Knowledge Graph

Tables
──────
  concepts       — one row per deduplicated concept extracted from a document
  concept_edges  — directed labelled edge between two concepts (part_of | related_to)
  concept_chunks — evidence links: which chunks support a concept
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Float, ForeignKey, Integer, String, Text, DateTime, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Concept(Base):
    __tablename__ = "concepts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 768-dim embedding of the concept name (used for deduplication)
    embedding: Mapped[list[float] | None] = mapped_column(ARRAY(Float), nullable=True)
    # Nearest canonical topic (cross-student leaderboard grouping), if similarity ≥ threshold
    canonical_topic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("canonical_topics.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    canonical_match_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # ── relationships ──────────────────────────────────────────────────────────
    document: Mapped["Document"] = relationship("Document", back_populates="concepts")  # type: ignore[name-defined]
    canonical_topic: Mapped["CanonicalTopic | None"] = relationship(
        "CanonicalTopic",
        back_populates="concepts",
    )

    source_edges: Mapped[list[ConceptEdge]] = relationship(
        "ConceptEdge",
        foreign_keys="ConceptEdge.source_id",
        back_populates="source",
        cascade="all, delete-orphan",
    )
    target_edges: Mapped[list[ConceptEdge]] = relationship(
        "ConceptEdge",
        foreign_keys="ConceptEdge.target_id",
        back_populates="target",
        cascade="all, delete-orphan",
    )
    chunk_links: Mapped[list[ConceptChunk]] = relationship(
        "ConceptChunk",
        back_populates="concept",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Concept id={self.id} name={self.name!r}>"


class ConceptEdge(Base):
    """Directed, typed edge between two concepts."""

    __tablename__ = "concept_edges"
    __table_args__ = (
        UniqueConstraint("source_id", "target_id", "edge_type", name="uq_concept_edge"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Allowed values: "part_of" | "related_to"
    edge_type: Mapped[str] = mapped_column(String(50), nullable=False)
    weight: Mapped[float] = mapped_column(Float, nullable=False, server_default="1.0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    source: Mapped[Concept] = relationship(
        "Concept", foreign_keys=[source_id], back_populates="source_edges"
    )
    target: Mapped[Concept] = relationship(
        "Concept", foreign_keys=[target_id], back_populates="target_edges"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ConceptEdge {self.source_id} --[{self.edge_type}]--> {self.target_id}>"


class ConceptChunk(Base):
    """Junction: which chunk(s) provide evidence for a concept."""

    __tablename__ = "concept_chunks"
    __table_args__ = (
        UniqueConstraint("concept_id", "chunk_id", name="uq_concept_chunk"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    concept_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Short excerpt that was the evidence for this concept in this chunk
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    concept: Mapped[Concept] = relationship("Concept", back_populates="chunk_links")
    chunk: Mapped["Chunk"] = relationship("Chunk")  # type: ignore[name-defined]

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ConceptChunk concept={self.concept_id} chunk={self.chunk_id}>"
