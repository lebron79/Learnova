"""
Concepts router — Phase 5: Knowledge Graph

Endpoints
─────────
  POST   /concepts/extract/{document_id}      Run LLM extraction for a document
  GET    /concepts/document/{document_id}     List all concepts (with edges) for a doc
  GET    /concepts/graph/{document_id}        Full graph JSON for a document
  GET    /concepts/{concept_id}               Get a single concept with detail
  DELETE /concepts/{concept_id}               Delete a concept (cascades edges + links)
"""

from __future__ import annotations

import uuid
import logging

import asyncio
import json as _json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select, delete
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.deps import get_current_active_user
from app.database import get_db
from app.models.concept import Concept, ConceptEdge, ConceptChunk
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.user import User
from app.schemas.concept import (
    ChunkLinkOut,
    ConceptDetail,
    ConceptGraph,
    ConceptGraphEdge,
    ConceptNode,
    ConceptOut,
    DeleteResponse,
    EdgeOut,
    ExtractionResponse,
)
from app.services.concept_extractor import extract_concepts_for_document, check_llm_reachable

log = logging.getLogger(__name__)

router = APIRouter(prefix="/concepts", tags=["Concepts"])


# ── Helpers ────────────────────────────────────────────────────────────────────

async def _get_owned_document(
    document_id: uuid.UUID,
    current_user: User,
    db: AsyncSession,
) -> Document:
    """Return the document if it belongs to the current user, else 404."""
    stmt = select(Document).where(
        Document.id == document_id,
        Document.user_id == current_user.id,
    )
    result = await db.execute(stmt)
    doc = result.scalar_one_or_none()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    return doc


def _edge_out(edge: ConceptEdge, source_name: str = "", target_name: str = "") -> EdgeOut:
    return EdgeOut(
        id=edge.id,
        source_id=edge.source_id,
        target_id=edge.target_id,
        edge_type=edge.edge_type,  # type: ignore[arg-type]
        weight=edge.weight,
        source_name=source_name,
        target_name=target_name,
    )


# ── POST /concepts/extract/{document_id} ──────────────────────────────────────

@router.post(
    "/extract/{document_id}",
    response_model=ExtractionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Extract concepts from a document (re-runnable)",
)
async def extract_concepts(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ExtractionResponse:
    doc = await _get_owned_document(document_id, current_user, db)

    if doc.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Document is not ready (current status: {doc.status}).",
        )

    # ── Check LLM is reachable before doing any work ──────────────────────────
    try:
        await check_llm_reachable(settings)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )

    # ── Load all chunks for this document ─────────────────────────────────────
    stmt = select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.chunk_index)
    result = await db.execute(stmt)
    chunks = list(result.scalars().all())

    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Document has no chunks to extract concepts from.",
        )

    # ── Wipe existing concepts for this document (re-extract clean) ────────────
    await db.execute(delete(Concept).where(Concept.document_id == document_id))
    await db.flush()

    # ── Run extraction pipeline ────────────────────────────────────────────────
    extraction = await extract_concepts_for_document(chunks, settings)

    if not extraction.concepts:
        await db.commit()
        return ExtractionResponse(
            document_id=document_id,
            concepts_created=0,
            edges_created=0,
            evidence_links_created=0,
            message=(
                "No concepts extracted. Make sure an LLM is configured "
                "(set OPENAI_API_KEY or OLLAMA_BASE_URL in your .env)."
            ),
        )

    # ── Persist Concept rows ───────────────────────────────────────────────────
    # Reuse embeddings already computed inside the extractor (ec.embedding)
    name_to_concept: dict[str, Concept] = {}
    for ec in extraction.concepts:
        orm_concept = Concept(
            document_id=document_id,
            name=ec.name,
            description=ec.description or None,
            embedding=ec.embedding if ec.embedding else None,
        )
        db.add(orm_concept)
        name_to_concept[ec.name] = orm_concept

    await db.flush()  # assign UUIDs

    # ── Persist ConceptEdge rows ───────────────────────────────────────────────
    edges_created = 0
    seen_edges: set[tuple[uuid.UUID, uuid.UUID, str]] = set()

    for ec in extraction.concepts:
        source = name_to_concept.get(ec.name)
        if source is None:
            continue

        for rel_name in ec.related_to:
            target = name_to_concept.get(rel_name)
            if target is None or target.id == source.id:
                continue
            key = (source.id, target.id, "related_to")
            if key not in seen_edges:
                db.add(ConceptEdge(
                    source_id=source.id,
                    target_id=target.id,
                    edge_type="related_to",
                ))
                seen_edges.add(key)
                edges_created += 1

        for parent_name in ec.part_of:
            parent = name_to_concept.get(parent_name)
            if parent is None or parent.id == source.id:
                continue
            key = (source.id, parent.id, "part_of")
            if key not in seen_edges:
                db.add(ConceptEdge(
                    source_id=source.id,
                    target_id=parent.id,
                    edge_type="part_of",
                ))
                seen_edges.add(key)
                edges_created += 1

    await db.flush()

    # ── Persist ConceptChunk evidence links ────────────────────────────────────
    # Build chunk_id string → Chunk.id UUID map
    chunk_id_map: dict[str, uuid.UUID] = {str(ch.id): ch.id for ch in chunks}

    links_created = 0
    seen_links: set[tuple[uuid.UUID, uuid.UUID]] = set()

    for ec in extraction.concepts:
        concept_orm = name_to_concept.get(ec.name)
        if concept_orm is None:
            continue
        chunk_ids = extraction.chunk_evidence.get(ec.name, [])
        evidence_text = extraction.evidence_texts.get(ec.name, "")

        for cid_str in chunk_ids:
            cid = chunk_id_map.get(cid_str)
            if cid is None:
                continue
            key = (concept_orm.id, cid)
            if key not in seen_links:
                db.add(ConceptChunk(
                    concept_id=concept_orm.id,
                    chunk_id=cid,
                    evidence=evidence_text[:500] if evidence_text else None,
                ))
                seen_links.add(key)
                links_created += 1

    await db.commit()

    return ExtractionResponse(
        document_id=document_id,
        concepts_created=len(extraction.concepts),
        edges_created=edges_created,
        evidence_links_created=links_created,
        message=(
            f"Extracted {len(extraction.concepts)} concept(s), "
            f"{edges_created} edge(s), {links_created} evidence link(s)."
        ),
    )


# ── POST /concepts/extract-stream/{document_id}  (SSE) ────────────────────────

@router.post(
    "/extract-stream/{document_id}",
    summary="Extract concepts with live SSE progress",
    response_class=StreamingResponse,
)
async def extract_concepts_stream(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> StreamingResponse:
    """Same as /extract but streams progress events over SSE."""
    doc = await _get_owned_document(document_id, current_user, db)
    if doc.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Document is not ready (status: {doc.status}).",
        )

    stmt = select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.chunk_index)
    result = await db.execute(stmt)
    chunks = list(result.scalars().all())

    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Document has no chunks.",
        )

    # ── Check LLM is reachable ─────────────────────────────────────────────────
    try:
        await check_llm_reachable(settings)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )

    await db.execute(delete(Concept).where(Concept.document_id == document_id))
    await db.flush()

    async def event_stream():
        queue: asyncio.Queue = asyncio.Queue()

        async def on_progress(done: int, total: int, raw_count: int) -> None:
            await queue.put({"type": "progress", "done": done, "total": total, "raw": raw_count})

        task = asyncio.create_task(
            extract_concepts_for_document(chunks, settings, on_progress=on_progress)
        )

        # Stream progress until extraction task finishes
        while not task.done():
            try:
                item = await asyncio.wait_for(queue.get(), timeout=1.0)
                yield f"data: {_json.dumps(item)}\n\n"
            except asyncio.TimeoutError:
                yield "data: {\"type\":\"ping\"}\n\n"  # keepalive

        # Drain any remaining progress events
        while not queue.empty():
            item = queue.get_nowait()
            yield f"data: {_json.dumps(item)}\n\n"

        extraction = task.result()

        if not extraction.concepts:
            await db.commit()
            yield f"data: {_json.dumps({'type': 'done', 'concepts_created': 0, 'edges_created': 0, 'links_created': 0, 'message': 'No concepts extracted.'})}\n\n"
            return

        # ── Persist ────────────────────────────────────────────────────────────
        name_to_concept: dict[str, Concept] = {}
        for ec in extraction.concepts:
            orm_concept = Concept(
                document_id=document_id,
                name=ec.name,
                description=ec.description or None,
                embedding=ec.embedding if ec.embedding else None,
            )
            db.add(orm_concept)
            name_to_concept[ec.name] = orm_concept
        await db.flush()

        edges_created = 0
        seen_edges: set[tuple[uuid.UUID, uuid.UUID, str]] = set()
        for ec in extraction.concepts:
            source = name_to_concept.get(ec.name)
            if not source:
                continue
            for rel_name in ec.related_to:
                target = name_to_concept.get(rel_name)
                if not target or target.id == source.id:
                    continue
                key = (source.id, target.id, "related_to")
                if key not in seen_edges:
                    db.add(ConceptEdge(source_id=source.id, target_id=target.id, edge_type="related_to"))
                    seen_edges.add(key)
                    edges_created += 1
            for parent_name in ec.part_of:
                parent = name_to_concept.get(parent_name)
                if not parent or parent.id == source.id:
                    continue
                key = (source.id, parent.id, "part_of")
                if key not in seen_edges:
                    db.add(ConceptEdge(source_id=source.id, target_id=parent.id, edge_type="part_of"))
                    seen_edges.add(key)
                    edges_created += 1
        await db.flush()

        chunk_id_map: dict[str, uuid.UUID] = {str(ch.id): ch.id for ch in chunks}
        links_created = 0
        seen_links: set[tuple[uuid.UUID, uuid.UUID]] = set()
        for ec in extraction.concepts:
            concept_orm = name_to_concept.get(ec.name)
            if not concept_orm:
                continue
            for cid_str in extraction.chunk_evidence.get(ec.name, []):
                cid = chunk_id_map.get(cid_str)
                if not cid:
                    continue
                key = (concept_orm.id, cid)
                if key not in seen_links:
                    db.add(ConceptChunk(
                        concept_id=concept_orm.id,
                        chunk_id=cid,
                        evidence=(extraction.evidence_texts.get(ec.name, "") or "")[:500] or None,
                    ))
                    seen_links.add(key)
                    links_created += 1

        await db.commit()
        done_payload = _json.dumps({
            "type": "done",
            "concepts_created": len(extraction.concepts),
            "edges_created": edges_created,
            "links_created": links_created,
            "message": f"Extracted {len(extraction.concepts)} concepts, {edges_created} edges.",
        })
        yield f"data: {done_payload}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── GET /concepts/document/{document_id} ────────────────────────────────────

@router.get(
    "/document/{document_id}",
    response_model=list[ConceptDetail],
    summary="List all concepts for a document",
)
async def list_concepts(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> list[ConceptDetail]:
    await _get_owned_document(document_id, current_user, db)

    stmt = (
        select(Concept)
        .where(Concept.document_id == document_id)
        .options(
            selectinload(Concept.source_edges),
            selectinload(Concept.chunk_links),
        )
        .order_by(Concept.name)
    )
    result = await db.execute(stmt)
    concepts = list(result.scalars().all())

    # Build a name lookup for enriched edge output
    id_to_name: dict[uuid.UUID, str] = {c.id: c.name for c in concepts}

    output: list[ConceptDetail] = []
    for c in concepts:
        edges_out = [
            _edge_out(e, c.name, id_to_name.get(e.target_id, ""))
            for e in c.source_edges
        ]
        links_out = [
            ChunkLinkOut(chunk_id=lk.chunk_id, evidence=lk.evidence)
            for lk in c.chunk_links
        ]
        output.append(
            ConceptDetail(
                id=c.id,
                document_id=c.document_id,
                name=c.name,
                description=c.description,
                created_at=c.created_at,
                source_edges=edges_out,
                chunk_links=links_out,
            )
        )

    return output


# ── GET /concepts/graph/{document_id} ─────────────────────────────────────────

@router.get(
    "/graph/{document_id}",
    response_model=ConceptGraph,
    summary="Full knowledge graph for a document",
)
async def get_graph(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ConceptGraph:
    await _get_owned_document(document_id, current_user, db)

    # Load concepts
    stmt_c = select(Concept).where(Concept.document_id == document_id)
    result_c = await db.execute(stmt_c)
    concepts = list(result_c.scalars().all())
    concept_ids = {c.id for c in concepts}

    # Load edges whose both ends belong to this document
    stmt_e = select(ConceptEdge).where(ConceptEdge.source_id.in_(concept_ids))
    result_e = await db.execute(stmt_e)
    edges = list(result_e.scalars().all())

    nodes = [ConceptNode(id=c.id, name=c.name, description=c.description) for c in concepts]

    graph_edges = [
        ConceptGraphEdge(
            source=e.source_id,
            target=e.target_id,
            edge_type=e.edge_type,  # type: ignore[arg-type]
            weight=e.weight,
        )
        for e in edges
        if e.target_id in concept_ids
    ]

    return ConceptGraph(
        document_id=document_id,
        nodes=nodes,
        edges=graph_edges,
        node_count=len(nodes),
        edge_count=len(graph_edges),
    )


# ── GET /concepts/{concept_id} ────────────────────────────────────────────────

@router.get(
    "/{concept_id}",
    response_model=ConceptDetail,
    summary="Get a single concept with edges and evidence",
)
async def get_concept(
    concept_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ConceptDetail:
    stmt = (
        select(Concept)
        .where(Concept.id == concept_id)
        .options(
            selectinload(Concept.source_edges),
            selectinload(Concept.chunk_links),
            selectinload(Concept.document),
        )
    )
    result = await db.execute(stmt)
    concept = result.scalar_one_or_none()

    if concept is None or concept.document.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found.")

    out = ConceptDetail(
        id=concept.id,
        document_id=concept.document_id,
        name=concept.name,
        description=concept.description,
        created_at=concept.created_at,
        source_edges=[_edge_out(e) for e in concept.source_edges],
        chunk_links=[
            ChunkLinkOut(chunk_id=lk.chunk_id, evidence=lk.evidence)
            for lk in concept.chunk_links
        ],
    )

    return out


# ── DELETE /concepts/{concept_id} ────────────────────────────────────────────

@router.delete(
    "/{concept_id}",
    response_model=DeleteResponse,
    summary="Delete a concept (cascades edges and evidence links)",
)
async def delete_concept(
    concept_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> DeleteResponse:
    stmt = (
        select(Concept)
        .where(Concept.id == concept_id)
        .options(selectinload(Concept.document))
    )
    result = await db.execute(stmt)
    concept = result.scalar_one_or_none()

    if concept is None or concept.document.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found.")

    await db.delete(concept)
    await db.commit()
    return DeleteResponse(detail=f"Concept '{concept.name}' deleted.")
