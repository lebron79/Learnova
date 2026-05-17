"""Match extracted PDF figures to concepts for flashcard image attachment."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from typing import Any

from app.models.chunk import Chunk
from app.models.figure import Figure

# Align with pdf.MIN_FIGURE_PIXELS — figures below this are filtered at extract time.
_MIN_FIGURE_SIDE = 150
_SIZE_BONUS_THRESHOLD = _MIN_FIGURE_SIDE * _MIN_FIGURE_SIDE

# Page co-location alone is sufficient to link (was 1.2, which rejected valid matches).
_MIN_LINK_SCORE = 1.0

_STOP = frozenset(
    {"the", "and", "for", "with", "that", "this", "from", "are", "was", "has", "have", "its", "not", "but"}
)


def _keyword_set(text: str) -> set[str]:
    return {
        w
        for w in re.sub(r"[^a-z0-9 ]", " ", text.lower()).split()
        if len(w) >= 3 and w not in _STOP
    }


@dataclass
class FigureLinkingResult:
    figure_ocr_map: dict[str, str]
    figure_id_map: dict[str, list[str]]
    concepts_linked: int
    figures_assigned: int
    figures_unassigned: int


def build_concept_figure_maps(
    concepts: list[Any],
    figures: list[Figure],
    concept_chunk_links: list[Any],
    chunks_by_id: dict[uuid.UUID, Chunk],
    *,
    page_slop: int = 1,
) -> FigureLinkingResult:
    """
    Map concept.name → figure UUID(s) for flashcard rendering.

    Signals (in order):
    1. Page overlap between concept evidence chunks and figure page (±page_slop).
    2. OCR keyword overlap on the same page (or adjacent).
    3. Global OCR ↔ concept keyword match (no page required).
    4. Assign remaining figures to concepts that still have none.
    """
    figure_ocr_map: dict[str, str] = {}
    figure_id_map: dict[str, list[str]] = {}

    if not figures or not concepts:
        return FigureLinkingResult(figure_ocr_map, figure_id_map, 0, 0, len(figures))

    page_to_figs: dict[int, list[tuple[str, str, int, int]]] = {}
    fid_to_ocr_full: dict[str, str] = {}
    for fig in figures:
        fid = str(fig.id)
        ocr = (fig.ocr_text or "").strip()
        if len(ocr) < 10:
            ocr = ""
        fid_to_ocr_full[fid] = ocr
        page_to_figs.setdefault(fig.page_number, []).append(
            (fid, ocr, fig.width or 0, fig.height or 0)
        )

    concept_id_to_name = {c.id: c.name for c in concepts}
    concept_id_to_obj = {c.id: c for c in concepts}
    concept_fig_scores: dict[str, dict[str, float]] = {}

    def _score_pair(
        cname: str,
        concept_obj: Any,
        evidence: str,
        page: int,
        fid: str,
        ocr_text: str,
        fw: int,
        fh: int,
        *,
        page_penalty: float = 0.0,
    ) -> float:
        score = 1.0 - page_penalty
        if fw * fh >= _SIZE_BONUS_THRESHOLD:
            score += 0.25
        concept_keywords = _keyword_set(
            cname + " " + (getattr(concept_obj, "description", None) or "") + " " + evidence
        )
        if ocr_text and concept_keywords:
            fig_words = _keyword_set(ocr_text)
            if fig_words:
                overlap = len(concept_keywords & fig_words)
                score += min(2.0, overlap * 0.4)
        return score

    for lk in concept_chunk_links:
        chunk = chunks_by_id.get(lk.chunk_id)
        if not chunk:
            continue
        cname = concept_id_to_name.get(lk.concept_id, "")
        if not cname:
            continue
        concept_obj = concept_id_to_obj.get(lk.concept_id)
        evidence = getattr(lk, "evidence", None) or ""

        for offset in range(0, page_slop + 1):
            penalty = 0.05 * offset  # same page preferred over neighbor
            for page in range(chunk.page_start - offset, chunk.page_end + offset + 1):
                if page < 1:
                    continue
                for fid, ocr_text, fw, fh in page_to_figs.get(page, []):
                    score = _score_pair(
                        cname, concept_obj, evidence, page, fid, ocr_text, fw, fh, page_penalty=penalty
                    )
                    scores = concept_fig_scores.setdefault(cname, {})
                    if fid not in scores or scores[fid] < score:
                        scores[fid] = score

    assigned_figs: set[str] = set()
    concept_order = sorted(
        concept_fig_scores.items(),
        key=lambda x: max(x[1].values()) if x[1] else 0,
        reverse=True,
    )
    for cname, scores in concept_order:
        ranked = sorted(
            [(fid, s) for fid, s in scores.items() if s >= _MIN_LINK_SCORE and fid not in assigned_figs],
            key=lambda x: x[1],
            reverse=True,
        )[:2]  # up to 2 figures per concept when page/OCR scores support it
        if not ranked:
            continue
        fids = [fid for fid, _ in ranked]
        figure_id_map[cname] = fids
        assigned_figs.update(fids)

    # Fallback: OCR keyword match without requiring concept-chunk page overlap.
    for fig in figures:
        fid = str(fig.id)
        if fid in assigned_figs:
            continue
        ocr = fid_to_ocr_full.get(fid, "")
        if not ocr:
            continue
        fig_words = _keyword_set(ocr)
        if not fig_words:
            continue
        best_cname: str | None = None
        best_overlap = 0
        for c in concepts:
            if c.name in figure_id_map:
                continue
            kws = _keyword_set(c.name + " " + (c.description or ""))
            overlap = len(kws & fig_words)
            if overlap >= 2 and overlap > best_overlap:
                best_overlap = overlap
                best_cname = c.name
        if best_cname:
            figure_id_map[best_cname] = [fid]
            assigned_figs.add(fid)

    # Fallback: concepts with no figure yet get one leftover each.
    unassigned = [str(f.id) for f in figures if str(f.id) not in assigned_figs]
    concepts_without = [c.name for c in concepts if c.name not in figure_id_map]
    for fid, cname in zip(unassigned, concepts_without):
        figure_id_map[cname] = [fid]
        assigned_figs.add(fid)

    unassigned = [str(f.id) for f in figures if str(f.id) not in assigned_figs]
    # Spread remaining figures across concepts (round-robin) so more slides are used.
    if unassigned and concepts:
        names = [c.name for c in concepts]
        for i, fid in enumerate(unassigned):
            cname = names[i % len(names)]
            figure_id_map.setdefault(cname, []).append(fid)
            assigned_figs.add(fid)

    for cname, fids in figure_id_map.items():
        ocr_snippets = [fid_to_ocr_full.get(fid, "") for fid in fids if fid_to_ocr_full.get(fid)]
        if ocr_snippets:
            figure_ocr_map[cname] = " | ".join(ocr_snippets)

    return FigureLinkingResult(
        figure_ocr_map=figure_ocr_map,
        figure_id_map=figure_id_map,
        concepts_linked=len(figure_id_map),
        figures_assigned=len(assigned_figs),
        figures_unassigned=max(0, len(figures) - len(assigned_figs)),
    )
