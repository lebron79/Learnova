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

import re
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
from app.models.study import Flashcard, Question, Summary
from app.models.user import User
from app.schemas.study import (
    FlashcardListResponse,
    FlashcardOut,
    GenerationResponse,
    QuestionListResponse,
    QuestionOut,
    SummaryListResponse,
    SummaryOut,
)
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

    # ── Build figure OCR map + figure ID map ──────────────────────────────────
    # Maps concept.name → OCR text (for LLM context) and figure UUIDs (for rendering)
    # Two-signal matching:
    #   Signal A (page proximity)  — figure is on a page touched by a concept chunk
    #   Signal B (text relevance)  — word overlap between concept keywords and figure OCR
    # We score each (concept, figure) pair and keep the top matches.
    figure_ocr_map: dict[str, str] = {}
    figure_id_map: dict[str, list[str]] = {}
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
        # Build a page → list[(figure_id, ocr_text, width, height)] lookup
        page_to_figs: dict[int, list[tuple[str, str, int, int]]] = {}
        for fig in figures:
            ocr = (fig.ocr_text or "").strip()
            # Skip figures with essentially no OCR content (likely decorative)
            if len(ocr) < 10:
                ocr = ""
            page_to_figs.setdefault(fig.page_number, []).append(
                (str(fig.id), ocr, fig.width or 0, fig.height or 0)
            )

        # chunk_id → chunk page range
        chunk_page_stmt = select(Chunk).where(Chunk.document_id == document_id)
        all_chunks = {c.id: c for c in (await db.execute(chunk_page_stmt)).scalars().all()}

        # For each concept, find pages covered by its chunks
        concept_chunks_stmt = (
            select(ConceptChunk)
            .where(ConceptChunk.concept_id.in_([c.id for c in concepts]))
        )
        concept_chunk_links = list(
            (await db.execute(concept_chunks_stmt)).scalars().all()
        )

        concept_id_to_name = {c.id: c.name for c in concepts}
        concept_id_to_obj = {c.id: c for c in concepts}

        # Build concept → candidate figures with relevance score
        # score = page_proximity (1.0) + text_relevance (0.0–2.0)
        concept_fig_scores: dict[str, dict[str, float]] = {}   # cname → {fid: score}

        def _keyword_set(text: str) -> set[str]:
            """Lower-cased words ≥ 3 chars from text, stop-words excluded."""
            _stop = {"the", "and", "for", "with", "that", "this", "from",
                     "are", "was", "has", "have", "its", "not", "but"}
            return {
                w for w in re.sub(r"[^a-z0-9 ]", " ", text.lower()).split()
                if len(w) >= 3 and w not in _stop
            }

        for lk in concept_chunk_links:
            chunk = all_chunks.get(lk.chunk_id)
            if not chunk:
                continue
            cname = concept_id_to_name.get(lk.concept_id, "")
            if not cname:
                continue
            concept_obj = concept_id_to_obj.get(lk.concept_id)
            concept_keywords = _keyword_set(
                cname + " " + (concept_obj.description or "") + " " + (lk.evidence or "")
            )

            for page in range(chunk.page_start, chunk.page_end + 1):
                for fid, ocr_text, fw, fh in page_to_figs.get(page, []):
                    # Base score: page proximity
                    score = 1.0

                    # Bonus: figure size (larger = more likely a real figure)
                    if fw * fh > 200 * 200:
                        score += 0.3

                    # Bonus: text relevance via keyword overlap
                    if ocr_text and concept_keywords:
                        fig_words = _keyword_set(ocr_text)
                        if fig_words:
                            overlap = len(concept_keywords & fig_words)
                            score += min(2.0, overlap * 0.4)

                    scores = concept_fig_scores.setdefault(cname, {})
                    if fid not in scores or scores[fid] < score:
                        scores[fid] = score

        # For each concept: sort candidates by score, take top 1, build maps
        # Each figure can only be assigned to ONE concept (the best match) to
        # prevent the same figure appearing on every flashcard.
        assigned_figs: set[str] = set()
        # Sort concepts by their best score descending so high-confidence
        # concept-figure pairs get first pick.
        concept_order = sorted(
            concept_fig_scores.items(),
            key=lambda x: max(x[1].values()) if x[1] else 0,
            reverse=True,
        )
        for cname, scores in concept_order:
            # Require text relevance (>1.3), not just page proximity (1.0)
            MIN_SCORE = 1.4
            ranked = sorted(
                [(fid, s) for fid, s in scores.items()
                 if s >= MIN_SCORE and fid not in assigned_figs],
                key=lambda x: x[1],
                reverse=True,
            )[:1]          # max 1 figure per concept

            if not ranked:
                continue

            fids = [fid for fid, _ in ranked]
            figure_id_map[cname] = fids
            assigned_figs.update(fids)

        # Build per-fid OCR lookup once
        fid_to_ocr_full: dict[str, str] = {}
        for fig_list in page_to_figs.values():
            for fid, ocr_text, *_ in fig_list:
                fid_to_ocr_full[fid] = ocr_text

        for cname, fids in figure_id_map.items():
            ocr_snippets = [fid_to_ocr_full.get(fid, "") for fid in fids if fid_to_ocr_full.get(fid)]
            if ocr_snippets:
                figure_ocr_map[cname] = " | ".join(ocr_snippets)

    # ── Generate FIRST (before deleting old data) ────────────────────────────
    # This way, if generation fails or times out the user keeps their old data.
    model_name = llm_model_name(settings)

    gen_summaries = await generate_summaries(chunks, settings)
    gen_flashcards = (
        await generate_flashcards(concepts, evidence_map, settings, figure_ocr_map, figure_id_map)
        if concepts else []
    )
    gen_questions = (
        await generate_questions(concepts, evidence_map, settings)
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

    # ── Figure maps (same logic as full generation) ────────────────────────────
    figure_ocr_map: dict[str, str] = {}
    figure_id_map: dict[str, list[str]] = {}
    figures = list(
        (
            await db.execute(
                select(Figure)
                .where(Figure.document_id == document_id)
                .order_by(Figure.page_number, Figure.figure_index)
            )
        ).scalars().all()
    )
    if figures:
        page_to_figs: dict[int, list[tuple[str, str, int, int]]] = {}
        for fig in figures:
            ocr = (fig.ocr_text or "").strip()
            if len(ocr) < 10:
                ocr = ""
            page_to_figs.setdefault(fig.page_number, []).append(
                (str(fig.id), ocr, fig.width or 0, fig.height or 0)
            )

        chunk_page_stmt = select(Chunk).where(Chunk.document_id == document_id)
        all_chunks_map = {c.id: c for c in (await db.execute(chunk_page_stmt)).scalars().all()}

        concept_chunks_stmt = (
            select(ConceptChunk).where(ConceptChunk.concept_id.in_(concept_ids))
        )
        concept_chunk_links = list((await db.execute(concept_chunks_stmt)).scalars().all())

        concept_id_to_name = {c.id: c.name for c in concepts}
        concept_id_to_obj = {c.id: c for c in concepts}
        concept_fig_scores: dict[str, dict[str, float]] = {}

        def _kw(text: str) -> set[str]:
            _stop = {"the", "and", "for", "with", "that", "this", "from",
                     "are", "was", "has", "have", "its", "not", "but"}
            return {w for w in re.sub(r"[^a-z0-9 ]", " ", text.lower()).split()
                    if len(w) >= 3 and w not in _stop}

        for lk in concept_chunk_links:
            chunk = all_chunks_map.get(lk.chunk_id)
            if not chunk:
                continue
            cname = concept_id_to_name.get(lk.concept_id, "")
            if not cname:
                continue
            concept_obj = concept_id_to_obj.get(lk.concept_id)
            kws = _kw(cname + " " + (concept_obj.description or "") + " " + (lk.evidence or ""))
            for page in range(chunk.page_start, chunk.page_end + 1):
                for fid, ocr_text, fw, fh in page_to_figs.get(page, []):
                    score = 1.0
                    if fw * fh > 200 * 200:
                        score += 0.3
                    if ocr_text and kws:
                        fig_words = _kw(ocr_text)
                        if fig_words:
                            score += min(2.0, len(kws & fig_words) * 0.4)
                    scores = concept_fig_scores.setdefault(cname, {})
                    if fid not in scores or scores[fid] < score:
                        scores[fid] = score

        fid_to_ocr: dict[str, str] = {}
        for fig_list in page_to_figs.values():
            for fid, ocr_text, *_ in fig_list:
                fid_to_ocr[fid] = ocr_text

        # Each figure can only go to ONE concept (best match)
        assigned_figs2: set[str] = set()
        concept_order2 = sorted(
            concept_fig_scores.items(),
            key=lambda x: max(x[1].values()) if x[1] else 0,
            reverse=True,
        )
        for cname, scores in concept_order2:
            ranked = sorted(
                [(fid, s) for fid, s in scores.items()
                 if s >= 1.4 and fid not in assigned_figs2],
                key=lambda x: x[1], reverse=True,
            )[:1]
            if not ranked:
                continue
            fids2 = [fid for fid, _ in ranked]
            figure_id_map[cname] = fids2
            assigned_figs2.update(fids2)
            ocr_snippets = [fid_to_ocr.get(fid, "") for fid in fids2 if fid_to_ocr.get(fid)]
            if ocr_snippets:
                figure_ocr_map[cname] = " | ".join(ocr_snippets)

    # ── Generate flashcards FIRST (keep old data until success) ──────────────
    model_name = llm_model_name(settings)
    gen_flashcards = await generate_flashcards(
        concepts, evidence_map, settings, figure_ocr_map, figure_id_map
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

    return GenerationResponse(
        document_id=document_id,
        summaries_created=0,
        flashcards_created=total_f,
        questions_created=0,
        model_used=model_name,
        message=(
            f"Re-generated {total_f} flashcard(s) using {model_name}."
            if model_name != "none"
            else "No LLM configured. Set OPENAI_API_KEY or OLLAMA_BASE_URL in .env to generate content."
        ),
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
