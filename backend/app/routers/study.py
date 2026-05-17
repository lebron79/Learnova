"""
Study router — Phase 6: Summaries, Flashcards & Question Bank

Endpoints
─────────
  POST   /study/generate/{document_id}         Generate all study materials (re-runnable)
  GET    /study/summaries/{document_id}         List summaries for a document
  GET    /study/flashcards/{document_id}        List flashcards (filter: difficulty, concept_id)
  GET    /study/questions/{document_id}         List questions (filter: difficulty, type, concept_id)
  DELETE /study/{document_id}                   Wipe all study materials for a document
"""

from __future__ import annotations

import uuid
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.deps import get_current_active_user
from app.database import get_db
from app.models.chunk import Chunk
from app.models.concept import Concept, ConceptChunk, ConceptEdge
from app.models.document import Document
from app.models.figure import Figure
from app.models.study import Flashcard, FlashcardDeckProgress, Question, Summary
from app.models.user import User
from app.schemas.study import (
    FlashcardListResponse,
    FlashcardOut,
    FlashcardProgressOut,
    FlashcardProgressUpsert,
    GenerationResponse,
    QuestionListResponse,
    QuestionOut,
    SummaryListResponse,
    SummaryOut,
)
from app.services.llm_usage import LLMAuditContext
from app.services.figure_linking import FigureLinkingResult, build_concept_figure_maps
from app.services.study_generator import (
    generate_flashcards,
    generate_questions,
    generate_summaries,
    llm_model_name,
)
from app.services.concept_extractor import extract_concepts_for_document

log = logging.getLogger(__name__)

router = APIRouter(prefix="/study", tags=["Study Materials"])


# ── Helpers ────────────────────────────────────────────────────────────────────

async def _owned_doc(
    document_id: uuid.UUID,
    user: User,
    db: AsyncSession,
) -> Document:
    stmt = select(Document).where(
        Document.id == document_id,
        Document.user_id == user.id,
    )
    doc = (await db.execute(stmt)).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return doc


async def _ensure_document_concepts(
    document_id: uuid.UUID,
    chunks: list[Chunk],
    concepts: list[Concept],
    db: AsyncSession,
) -> list[Concept]:
    """Create concepts (+ edges + evidence links) if the document has none yet."""
    if concepts:
        return concepts
    if not chunks:
        return []

    extraction = await extract_concepts_for_document(chunks, settings)
    if not extraction.concepts:
        return []

    name_to_concept: dict[str, Concept] = {}
    for extracted in extraction.concepts:
        orm_concept = Concept(
            document_id=document_id,
            name=extracted.name,
            description=extracted.description or None,
            embedding=extracted.embedding if extracted.embedding else None,
        )
        db.add(orm_concept)
        name_to_concept[extracted.name] = orm_concept

    await db.flush()

    seen_edges: set[tuple[uuid.UUID, uuid.UUID, str]] = set()
    for extracted in extraction.concepts:
        source = name_to_concept.get(extracted.name)
        if source is None:
            continue

        for rel_name in extracted.related_to:
            target = name_to_concept.get(rel_name)
            if target is None or target.id == source.id:
                continue
            key = (source.id, target.id, "related_to")
            if key in seen_edges:
                continue
            db.add(ConceptEdge(
                source_id=source.id,
                target_id=target.id,
                edge_type="related_to",
            ))
            seen_edges.add(key)

        for parent_name in extracted.part_of:
            parent = name_to_concept.get(parent_name)
            if parent is None or parent.id == source.id:
                continue
            key = (source.id, parent.id, "part_of")
            if key in seen_edges:
                continue
            db.add(ConceptEdge(
                source_id=source.id,
                target_id=parent.id,
                edge_type="part_of",
            ))
            seen_edges.add(key)

    await db.flush()

    chunk_id_map: dict[str, uuid.UUID] = {str(ch.id): ch.id for ch in chunks}
    seen_links: set[tuple[uuid.UUID, uuid.UUID]] = set()
    for extracted in extraction.concepts:
        concept_orm = name_to_concept.get(extracted.name)
        if concept_orm is None:
            continue
        evidence_text = extraction.evidence_texts.get(extracted.name, "")
        for cid_str in extraction.chunk_evidence.get(extracted.name, []):
            chunk_id = chunk_id_map.get(cid_str)
            if chunk_id is None:
                continue
            key = (concept_orm.id, chunk_id)
            if key in seen_links:
                continue
            db.add(ConceptChunk(
                concept_id=concept_orm.id,
                chunk_id=chunk_id,
                evidence=evidence_text[:500] if evidence_text else None,
            ))
            seen_links.add(key)

    await db.flush()

    refreshed = list(
        (
            await db.execute(
                select(Concept)
                .where(Concept.document_id == document_id)
                .order_by(Concept.name)
            )
        ).scalars().all()
    )
    return refreshed


# ── POST /study/generate/{document_id} ────────────────────────────────────────

@router.post(
    "/generate/{document_id}",
    response_model=GenerationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate summaries, flashcards and questions for a document (re-runnable)",
)
async def generate_study_materials(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> GenerationResponse:
    doc = await _owned_doc(document_id, current_user, db)

    if doc.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Document not ready (status: {doc.status}).",
        )

    # ── Load chunks ────────────────────────────────────────────────────────────
    chunks = list(
        (
            await db.execute(
                select(Chunk)
                .where(Chunk.document_id == document_id)
                .order_by(Chunk.chunk_index)
            )
        ).scalars().all()
    )
    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Document has no chunks.",
        )

    # ── Load concepts (auto-extract fallback if missing) ───────────────────────
    concepts = list(
        (
            await db.execute(
                select(Concept)
                .where(Concept.document_id == document_id)
                .order_by(Concept.name)
            )
        ).scalars().all()
    )
    had_existing_concepts = bool(concepts)
    if not concepts:
        concepts = await _ensure_document_concepts(document_id, chunks, concepts, db)
        if concepts:
            log.info(
                "Auto-extracted %d concept(s) for document %s during study generation.",
                len(concepts),
                document_id,
            )

    # Build evidence map: concept.name → evidence text (from ConceptChunk)
    evidence_map: dict[str, str] = {}
    if concepts:
        concept_ids = [c.id for c in concepts]
        links = list(
            (
                await db.execute(
                    select(ConceptChunk)
                    .where(ConceptChunk.concept_id.in_(concept_ids))
                )
            ).scalars().all()
        )
        # concat all evidence snippets per concept
        for lk in links:
            if lk.evidence:
                cname = next((c.name for c in concepts if c.id == lk.concept_id), "")
                if cname:
                    evidence_map[cname] = (evidence_map.get(cname, "") + " " + lk.evidence).strip()

        # fallback: if a concept has no evidence link, use its description
        for c in concepts:
            if c.name not in evidence_map:
                evidence_map[c.name] = c.description or ""

    figure_ocr_map: dict[str, str] = {}
    figure_id_map: dict[str, list[str]] = {}
    figure_link: FigureLinkingResult | None = None
    figures = list(
        (
            await db.execute(
                select(Figure)
                .where(Figure.document_id == document_id)
                .order_by(Figure.page_number, Figure.figure_index)
            )
        ).scalars().all()
    )
    if figures and concepts:
        all_chunks = {
            c.id: c
            for c in (await db.execute(select(Chunk).where(Chunk.document_id == document_id))).scalars().all()
        }
        concept_chunk_links = list(
            (
                await db.execute(
                    select(ConceptChunk).where(ConceptChunk.concept_id.in_([c.id for c in concepts]))
                )
            ).scalars().all()
        )
        figure_link = build_concept_figure_maps(
            concepts, figures, concept_chunk_links, all_chunks
        )
        figure_ocr_map = figure_link.figure_ocr_map
        figure_id_map = figure_link.figure_id_map

    # ── Generate FIRST (before deleting old data) ────────────────────────────
    # This way, if generation fails or times out the user keeps their old data.
    model_name = llm_model_name(settings)

    audit = LLMAuditContext(db=db, user_id=current_user.id, document_id=document_id)

    gen_summaries = await generate_summaries(chunks, settings, audit=audit)
    gen_flashcards = (
        await generate_flashcards(
            concepts,
            evidence_map,
            settings,
            figure_ocr_map,
            figure_id_map,
            audit=audit,
        )
        if concepts else []
    )
    gen_questions = (
        await generate_questions(concepts, evidence_map, settings, audit=audit)
        if concepts else []
    )

    # ── Only NOW wipe old study materials (generation succeeded) ──────────────
    for model in (Summary, Flashcard, Question):
        await db.execute(delete(model).where(model.document_id == document_id))
    await db.flush()

    # ── Concept name → id lookup ───────────────────────────────────────────────
    name_to_id: dict[str, uuid.UUID] = {c.name: c.id for c in concepts}

    # ── Persist summaries ──────────────────────────────────────────────────────
    for gs in gen_summaries:
        db.add(Summary(
            document_id=document_id,
            chapter_index=gs.chapter_index,
            chapter_title=gs.chapter_title or None,
            content=gs.content,
            key_points=gs.key_points,
            model_used=model_name,
        ))

    # ── Persist flashcards ─────────────────────────────────────────────────────
    for gf in gen_flashcards:
        fd: dict | None = None
        if gf.math_content or gf.figure_description or gf.chart_data or gf.figure_ids:
            fd = {
                "math_content": gf.math_content,
                "figure_description": gf.figure_description,
                "chart_data": gf.chart_data,
                "figure_ids": gf.figure_ids,
            }
        db.add(Flashcard(
            document_id=document_id,
            concept_id=name_to_id.get(gf.concept_name),
            front=gf.front,
            back=gf.back,
            difficulty=gf.difficulty,
            figure_data=fd,
        ))

    # ── Persist questions ──────────────────────────────────────────────────────
    for gq in gen_questions:
        db.add(Question(
            document_id=document_id,
            concept_id=name_to_id.get(gq.concept_name),
            stem=gq.stem,
            question_type=gq.question_type,
            options=gq.options,
            answer=gq.answer,
            explanation=gq.explanation,
            difficulty=gq.difficulty,
            citations=gq.citations,
        ))

    await db.commit()

    total_s = len(gen_summaries)
    total_f = len(gen_flashcards)
    total_q = len(gen_questions)

    no_concepts_for_study = not concepts
    message = (
        f"Generated {total_s} summary section(s), "
        f"{total_f} flashcard(s), {total_q} question(s) "
        f"using {model_name}."
    )
    if model_name == "none":
        message = (
            "No LLM configured. Set OPENAI_API_KEY or OLLAMA_BASE_URL "
            "in .env to generate content."
        )
    elif no_concepts_for_study:
        message += " No concepts were found/extracted, so flashcards and questions were skipped."
    elif not had_existing_concepts:
        message += " Concepts were auto-extracted during generation."
    if figure_link and figures:
        cards_with_figs = sum(1 for gf in gen_flashcards if gf.figure_ids)
        unique_fig_ids = {
            fid for gf in gen_flashcards for fid in (gf.figure_ids or [])
        }
        message += (
            f" Figures: {len(figures)} extracted; {figure_link.figures_assigned} assigned to"
            f" {figure_link.concepts_linked} concept(s); {len(unique_fig_ids)} distinct image(s) on"
            f" {cards_with_figs} flashcard(s)."
        )
        if figure_link.figures_unassigned:
            message += (
                f" {figure_link.figures_unassigned} figure(s) had no concept match and are"
                " not shown on flashcards."
            )

    return GenerationResponse(
        document_id=document_id,
        summaries_created=total_s,
        flashcards_created=total_f,
        questions_created=total_q,
        model_used=model_name,
        message=message,
    )


# ── POST /study/generate/flashcards-only/{document_id} ────────────────────────
# Lighter endpoint: only wipes and regenerates flashcards — keeps summaries and
# questions intact.  Used by the "Re-generate" button on the Flashcards page.

@router.post(
    "/generate/flashcards-only/{document_id}",
    response_model=GenerationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Re-generate flashcards only (keeps summaries and questions)",
)
async def regenerate_flashcards_only(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> GenerationResponse:
    doc = await _owned_doc(document_id, current_user, db)

    if doc.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Document not ready (status: {doc.status}).",
        )

    # ── Load concepts (auto-extract fallback if missing) ──────────────────────
    concepts = list(
        (
            await db.execute(
                select(Concept)
                .where(Concept.document_id == document_id)
                .order_by(Concept.name)
            )
        ).scalars().all()
    )
    if not concepts:
        chunks = list(
            (
                await db.execute(
                    select(Chunk)
                    .where(Chunk.document_id == document_id)
                    .order_by(Chunk.chunk_index)
                )
            ).scalars().all()
        )
        concepts = await _ensure_document_concepts(document_id, chunks, concepts, db)

    if not concepts:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No concepts found and auto-extraction returned none. Try /concepts extraction first.",
        )

    # ── Evidence map ───────────────────────────────────────────────────────────
    evidence_map: dict[str, str] = {}
    concept_ids = [c.id for c in concepts]
    links = list(
        (
            await db.execute(
                select(ConceptChunk).where(ConceptChunk.concept_id.in_(concept_ids))
            )
        ).scalars().all()
    )
    for lk in links:
        if lk.evidence:
            cname = next((c.name for c in concepts if c.id == lk.concept_id), "")
            if cname:
                evidence_map[cname] = (evidence_map.get(cname, "") + " " + lk.evidence).strip()
    for c in concepts:
        if c.name not in evidence_map:
            evidence_map[c.name] = c.description or ""

    figure_ocr_map: dict[str, str] = {}
    figure_id_map: dict[str, list[str]] = {}
    figure_link: FigureLinkingResult | None = None
    figures = list(
        (
            await db.execute(
                select(Figure)
                .where(Figure.document_id == document_id)
                .order_by(Figure.page_number, Figure.figure_index)
            )
        ).scalars().all()
    )
    if figures and concepts:
        all_chunks_map = {
            c.id: c
            for c in (await db.execute(select(Chunk).where(Chunk.document_id == document_id))).scalars().all()
        }
        concept_chunk_links = list(
            (
                await db.execute(
                    select(ConceptChunk).where(ConceptChunk.concept_id.in_(concept_ids))
                )
            ).scalars().all()
        )
        figure_link = build_concept_figure_maps(
            concepts, figures, concept_chunk_links, all_chunks_map
        )
        figure_ocr_map = figure_link.figure_ocr_map
        figure_id_map = figure_link.figure_id_map

    # ── Generate flashcards FIRST (keep old data until success) ──────────────
    model_name = llm_model_name(settings)
    audit = LLMAuditContext(db=db, user_id=current_user.id, document_id=document_id)
    gen_flashcards = await generate_flashcards(
        concepts,
        evidence_map,
        settings,
        figure_ocr_map,
        figure_id_map,
        audit=audit,
    )

    # ── Only NOW wipe old flashcards ───────────────────────────────────────────
    await db.execute(delete(Flashcard).where(Flashcard.document_id == document_id))
    await db.flush()

    name_to_id: dict[str, uuid.UUID] = {c.name: c.id for c in concepts}
    for gf in gen_flashcards:
        fd: dict | None = None
        if gf.math_content or gf.figure_description or gf.chart_data or gf.figure_ids:
            fd = {
                "math_content": gf.math_content,
                "figure_description": gf.figure_description,
                "chart_data": gf.chart_data,
                "figure_ids": gf.figure_ids,
            }
        db.add(Flashcard(
            document_id=document_id,
            concept_id=name_to_id.get(gf.concept_name),
            front=gf.front,
            back=gf.back,
            difficulty=gf.difficulty,
            figure_data=fd,
        ))

    await db.commit()
    total_f = len(gen_flashcards)
    cards_with_figs = sum(1 for gf in gen_flashcards if gf.figure_ids)

    message = (
        f"Re-generated {total_f} flashcard(s) using {model_name}."
        if model_name != "none"
        else "No LLM configured. Set OPENAI_API_KEY or OLLAMA_BASE_URL in .env to generate content."
    )
    if figure_link and figures:
        unique_fig_ids = {fid for gf in gen_flashcards for fid in (gf.figure_ids or [])}
        message += (
            f" Figures: {len(figures)} extracted; {figure_link.figures_assigned} assigned to"
            f" {figure_link.concepts_linked} concept(s); {len(unique_fig_ids)} distinct image(s) on"
            f" {cards_with_figs} flashcard(s)."
        )
        if figure_link.figures_unassigned:
            message += (
                f" {figure_link.figures_unassigned} figure(s) had no concept match and are"
                " not shown on flashcards."
            )

    return GenerationResponse(
        document_id=document_id,
        summaries_created=0,
        flashcards_created=total_f,
        questions_created=0,
        model_used=model_name,
        message=message,
    )


# ── GET /study/summaries/{document_id} ────────────────────────────────────────

@router.get(
    "/summaries/{document_id}",
    response_model=SummaryListResponse,
    summary="List chapter summaries for a document",
)
async def list_summaries(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> SummaryListResponse:
    await _owned_doc(document_id, current_user, db)

    rows = list(
        (
            await db.execute(
                select(Summary)
                .where(Summary.document_id == document_id)
                .order_by(Summary.chapter_index)
            )
        ).scalars().all()
    )
    return SummaryListResponse(
        document_id=document_id,
        total=len(rows),
        summaries=[SummaryOut.model_validate(r) for r in rows],
    )


# ── GET /study/flashcards/{document_id} ───────────────────────────────────────

@router.get(
    "/flashcards/{document_id}",
    response_model=FlashcardListResponse,
    summary="List flashcards for a document",
)
async def list_flashcards(
    document_id: uuid.UUID,
    difficulty: str | None = Query(None, description="Filter: easy | medium | hard"),
    concept_id: uuid.UUID | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> FlashcardListResponse:
    await _owned_doc(document_id, current_user, db)

    stmt = select(Flashcard).where(Flashcard.document_id == document_id)
    if difficulty:
        stmt = stmt.where(Flashcard.difficulty == difficulty)
    if concept_id:
        stmt = stmt.where(Flashcard.concept_id == concept_id)
    stmt = stmt.order_by(Flashcard.created_at)

    rows = list((await db.execute(stmt)).scalars().all())
    return FlashcardListResponse(
        document_id=document_id,
        total=len(rows),
        flashcards=[FlashcardOut.model_validate(r) for r in rows],
    )


def _deck_difficulty_key(difficulty: str | None) -> str:
    return (difficulty or "").strip().lower()


# ── GET /study/flashcards/progress/{document_id} ──────────────────────────────

@router.get(
    "/flashcards/progress/{document_id}",
    response_model=FlashcardProgressOut,
    summary="Get saved flashcard deck position for resume",
)
async def get_flashcard_deck_progress(
    document_id: uuid.UUID,
    difficulty: str | None = Query(None, description="Same filter as list flashcards: easy | medium | hard"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> FlashcardProgressOut:
    await _owned_doc(document_id, current_user, db)
    key = _deck_difficulty_key(difficulty)
    row = (
        (
            await db.execute(
                select(FlashcardDeckProgress).where(
                    FlashcardDeckProgress.user_id == current_user.id,
                    FlashcardDeckProgress.document_id == document_id,
                    FlashcardDeckProgress.difficulty_key == key,
                )
            )
        )
        .scalars()
        .one_or_none()
    )
    if row is None:
        return FlashcardProgressOut(
            document_id=document_id,
            difficulty_key=key,
            current_index=0,
            deck_total=None,
            updated_at=None,
        )
    return FlashcardProgressOut(
        document_id=document_id,
        difficulty_key=row.difficulty_key,
        current_index=row.current_index,
        deck_total=row.deck_total,
        updated_at=row.updated_at,
    )


# ── PUT /study/flashcards/progress/{document_id} ──────────────────────────────

@router.put(
    "/flashcards/progress/{document_id}",
    response_model=FlashcardProgressOut,
    summary="Save flashcard deck position (or reset to 0 to start over)",
)
async def upsert_flashcard_deck_progress(
    document_id: uuid.UUID,
    body: FlashcardProgressUpsert,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> FlashcardProgressOut:
    await _owned_doc(document_id, current_user, db)
    key = _deck_difficulty_key(body.difficulty_key)
    row = (
        (
            await db.execute(
                select(FlashcardDeckProgress).where(
                    FlashcardDeckProgress.user_id == current_user.id,
                    FlashcardDeckProgress.document_id == document_id,
                    FlashcardDeckProgress.difficulty_key == key,
                )
            )
        )
        .scalars()
        .one_or_none()
    )
    if row is None:
        row = FlashcardDeckProgress(
            user_id=current_user.id,
            document_id=document_id,
            difficulty_key=key,
            current_index=body.current_index,
            deck_total=body.deck_total,
        )
        db.add(row)
    else:
        row.current_index = body.current_index
        row.deck_total = body.deck_total
    await db.commit()
    await db.refresh(row)
    return FlashcardProgressOut(
        document_id=document_id,
        difficulty_key=row.difficulty_key,
        current_index=row.current_index,
        deck_total=row.deck_total,
        updated_at=row.updated_at,
    )


# ── GET /study/questions/{document_id} ────────────────────────────────────────

@router.get(
    "/questions/{document_id}",
    response_model=QuestionListResponse,
    summary="List questions for a document",
)
async def list_questions(
    document_id: uuid.UUID,
    difficulty: str | None = Query(None, description="Filter: easy | medium | hard"),
    question_type: str | None = Query(None, description="Filter: mcq | short_answer"),
    concept_id: uuid.UUID | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> QuestionListResponse:
    await _owned_doc(document_id, current_user, db)

    stmt = select(Question).where(Question.document_id == document_id)
    if difficulty:
        stmt = stmt.where(Question.difficulty == difficulty)
    if question_type:
        stmt = stmt.where(Question.question_type == question_type)
    if concept_id:
        stmt = stmt.where(Question.concept_id == concept_id)
    stmt = stmt.order_by(Question.difficulty, Question.created_at)

    rows = list((await db.execute(stmt)).scalars().all())
    return QuestionListResponse(
        document_id=document_id,
        total=len(rows),
        questions=[QuestionOut.model_validate(r) for r in rows],
    )


# ── DELETE /study/{document_id} ───────────────────────────────────────────────

@router.delete(
    "/{document_id}",
    summary="Delete all study materials for a document",
)
async def delete_study_materials(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    await _owned_doc(document_id, current_user, db)

    for model in (Summary, Flashcard, Question):
        await db.execute(delete(model).where(model.document_id == document_id))
    await db.commit()

    return {"detail": "All study materials deleted for this document."}
