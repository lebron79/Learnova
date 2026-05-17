"""Pydantic schemas for Phase 5 – Knowledge Graph endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


# ── Concept ────────────────────────────────────────────────────────────────────

class ConceptOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    name: str
    description: str | None
    created_at: datetime
    # Set when concept matched a global canonical topic (leaderboards / cross-student)
    canonical_topic_slug: str | None = None
    canonical_topic_title: str | None = None
    canonical_match_score: float | None = None

    model_config = {"from_attributes": True}


class ConceptDetail(ConceptOut):
    """Concept with its outgoing edges and evidence chunk IDs."""
    source_edges: list[EdgeOut] = []
    chunk_links: list[ChunkLinkOut] = []


# ── Edge ───────────────────────────────────────────────────────────────────────

class EdgeOut(BaseModel):
    id: uuid.UUID
    source_id: uuid.UUID
    target_id: uuid.UUID
    edge_type: Literal["part_of", "related_to"]
    weight: float
    # convenience: resolved names
    source_name: str = ""
    target_name: str = ""

    model_config = {"from_attributes": True}


# ── Evidence chunk link ────────────────────────────────────────────────────────

class ChunkLinkOut(BaseModel):
    chunk_id: uuid.UUID
    evidence: str | None

    model_config = {"from_attributes": True}


# ── Graph response (full document graph) ─────────────────────────────────────

class ConceptNode(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None


class ConceptGraphEdge(BaseModel):
    source: uuid.UUID
    target: uuid.UUID
    edge_type: Literal["part_of", "related_to"]
    weight: float


class ConceptGraph(BaseModel):
    document_id: uuid.UUID
    nodes: list[ConceptNode]
    edges: list[ConceptGraphEdge]
    node_count: int
    edge_count: int


# ── Extraction response ────────────────────────────────────────────────────────

class ExtractionResponse(BaseModel):
    document_id: uuid.UUID
    concepts_created: int
    edges_created: int
    evidence_links_created: int
    message: str


# ── Delete response ────────────────────────────────────────────────────────────

class DeleteResponse(BaseModel):
    detail: str


# ── Forward-ref resolution ─────────────────────────────────────────────────────
ConceptDetail.model_rebuild()
