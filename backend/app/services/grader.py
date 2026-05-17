# =============================================================================
#  grader.py — Learnova Grading Model v1 (Phase 8)
#
#  MCQ: exact match → 1.0 or 0.0 points.
#
#  Short answer (no generative LLM at grade time):
#    1. Bi-encoder: max cosine similarity (E5) vs canonical answer + aliases
#    2. Optional cross-encoder (BAAI/bge-reranker-base): relevance(student, ref+stem)
#    3. Blend: combined = (1-w)*cosine + w*cross_norm  (w from settings)
#    4. Three-zone decision curve on combined similarity:
#         sim < borderline (0.60)  → 0 points
#         sim >= full_credit (0.82) → 1.0 point
#         between → linear partial credit
# =============================================================================

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any

from app.config import settings as app_settings
from app.services.embedding import embed_passages, embed_queries, embed_query

log = logging.getLogger(__name__)

# Defaults when settings are not passed (tests / previews).
DEFAULT_BORDERLINE_LOW = 0.60
DEFAULT_CORRECT_THRESHOLD = 0.82

# Off-topic answers can score high on embedding alone (same broad domain).
_LEXICAL_STOP = frozenset(
    "a an the is are was were be been being to of in on at for and or but not "
    "it its this that with as by from into through during before after above below "
    "can could should would may might must will shall do does did done have has had "
    "i you he she they we my your their our".split()
)
_LEXICAL_MIN_FOR_PARTIAL = 0.08
_LEXICAL_SOFT_FLOOR = 0.16


@dataclass(frozen=True)
class GradingPolicy:
    borderline_low: float
    full_credit: float
    cross_encoder_enabled: bool
    cross_encoder_weight: float
    model_version: str


def _policy_from_settings(settings: Any | None) -> GradingPolicy:
    if settings is None or settings is app_settings:
        from app.services.grading_settings_store import get_active_policy

        return get_active_policy()
    w = float(getattr(settings, "GRADING_CROSS_ENCODER_WEIGHT", 0.5))
    return GradingPolicy(
        borderline_low=float(getattr(settings, "GRADING_BORDERLINE_LOW", DEFAULT_BORDERLINE_LOW)),
        full_credit=float(getattr(settings, "GRADING_FULL_CREDIT_THRESHOLD", DEFAULT_CORRECT_THRESHOLD)),
        cross_encoder_enabled=bool(getattr(settings, "GRADING_CROSS_ENCODER_ENABLED", False)),
        cross_encoder_weight=max(0.0, min(1.0, w)),
        model_version=str(getattr(settings, "GRADING_MODEL_VERSION", "v1-hybrid")),
    )


def _round_points(x: float) -> float:
    return round(float(x), 3)


def similarity_to_points(sim: float, policy: GradingPolicy) -> float:
    """Map similarity in [0, 1] to earned points in [0, 1] (three-zone curve)."""
    if sim < policy.borderline_low:
        return 0.0
    if sim >= policy.full_credit:
        return 1.0
    span = policy.full_credit - policy.borderline_low
    return _round_points((sim - policy.borderline_low) / span)


def _content_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if len(w) > 2 and w not in _LEXICAL_STOP}


def _lexical_overlap(student: str, references: list[str]) -> float:
    """Jaccard overlap on content words — catches same-domain but wrong-topic answers."""
    s = _content_tokens(student)
    if not s:
        return 0.0
    ref_tokens: set[str] = set()
    for ref in references:
        ref_tokens |= _content_tokens(ref)
    if not ref_tokens:
        return 1.0
    return len(s & ref_tokens) / len(s | ref_tokens)


def _apply_relevance_gate(
    combined: float,
    student: str,
    references: list[str],
    policy: GradingPolicy,
) -> float:
    overlap = _lexical_overlap(student, references)
    if overlap < _LEXICAL_MIN_FOR_PARTIAL:
        return min(combined, policy.borderline_low - 0.01)
    if overlap < _LEXICAL_SOFT_FLOOR:
        scale = overlap / _LEXICAL_SOFT_FLOOR
        return round(combined * scale, 4)
    return combined


def _blend_similarity(cosine: float, cross_norm: float, weight: float) -> float:
    w = max(0.0, min(1.0, weight))
    if w <= 0.0:
        return cosine
    return round((1.0 - w) * cosine + w * cross_norm, 4)


def _normalized_aliases(raw: list[str] | None) -> list[str]:
    if not raw:
        return []
    out: list[str] = []
    for a in raw:
        if isinstance(a, str) and (s := a.strip()) and s not in out:
            out.append(s)
    return out


def _reference_texts(correct_answer: str, grading_aliases: list[str] | None) -> list[tuple[str, str]]:
    """(role, text) with role canonical | alias."""
    rows: list[tuple[str, str]] = []
    c = correct_answer.strip()
    if c:
        rows.append(("canonical", c))
    for i, a in enumerate(_normalized_aliases(grading_aliases)):
        if c and a == c:
            continue
        rows.append((f"alias_{i + 1}", a))
    return rows


async def _cosine_vs_references_async(
    stripped_u: str,
    refs_rows: list[tuple[str, str]],
) -> tuple[float, list[float]]:
    """E5: student = query, references = passage (asymmetric — much better discrimination)."""
    refs = [t for _, t in refs_rows]
    if not stripped_u:
        return 0.0, []
    if not refs:
        user_v = await embed_query(stripped_u)
        blank_v = (await embed_passages([" "]))[0]
        sim = float(sum(a * b for a, b in zip(user_v, blank_v)))
        return sim, [sim]

    user_v = await embed_query(stripped_u)
    ref_vecs = await embed_passages(refs)
    sims = [
        float(sum(user_v[i] * ref_vecs[j][i] for i in range(len(user_v))))
        for j in range(len(ref_vecs))
    ]
    return (max(sims) if sims else 0.0), sims


async def _cross_encoder_vs_references(
    stem: str,
    stripped_u: str,
    refs: list[str],
    policy: GradingPolicy,
) -> tuple[float, list[float]]:
    if not policy.cross_encoder_enabled or not stripped_u or not refs:
        return 0.0, []
    from app.services.reranker import score_student_vs_references

    return await score_student_vs_references(stem, stripped_u, refs)


async def _short_answer_similarity_bundle(
    user_answer: str,
    correct_answer: str,
    grading_aliases: list[str] | None,
    *,
    stem: str = "",
    settings: Any | None = None,
) -> dict[str, Any]:
    policy = _policy_from_settings(settings)
    stripped_u = user_answer.strip()
    refs_rows = _reference_texts(correct_answer, grading_aliases)
    refs = [t for _, t in refs_rows]

    if not stripped_u:
        return {
            "policy": policy,
            "best_cosine": 1.0 if not refs else 0.0,
            "best_cross": 0.0,
            "combined": 1.0 if not refs else 0.0,
            "per_reference": [],
            "used_cross_encoder": False,
        }

    if not refs:
        vecs = await embed_passages([stripped_u, " "])
        sim = float(sum(a * b for a, b in zip(vecs[0], vecs[1])))
        return {
            "policy": policy,
            "best_cosine": sim,
            "best_cross": 0.0,
            "combined": sim,
            "per_reference": [
                {"role": "placeholder", "reference_excerpt": "(empty)", "cosine_similarity": round(sim, 4)}
            ],
            "used_cross_encoder": False,
        }

    best_cosine, cosine_per_ref = await _cosine_vs_references_async(stripped_u, refs_rows)
    best_cross, cross_per_ref = await _cross_encoder_vs_references(stem, stripped_u, refs, policy)
    used_cross = policy.cross_encoder_enabled and bool(cross_per_ref)
    combined = _blend_similarity(best_cosine, best_cross, policy.cross_encoder_weight) if used_cross else best_cosine
    combined = _apply_relevance_gate(combined, stripped_u, refs, policy)

    per_reference: list[dict[str, Any]] = []
    for i, (role, ref) in enumerate(refs_rows):
        excerpt = ref if len(ref) <= 200 else ref[:197] + "…"
        row: dict[str, Any] = {
            "role": role,
            "reference_excerpt": excerpt,
            "cosine_similarity": round(cosine_per_ref[i] if i < len(cosine_per_ref) else 0.0, 4),
        }
        if used_cross and i < len(cross_per_ref):
            row["cross_encoder_similarity"] = round(cross_per_ref[i], 4)
        per_reference.append(row)

    return {
        "policy": policy,
        "best_cosine": best_cosine,
        "best_cross": best_cross,
        "combined": combined,
        "per_reference": per_reference,
        "used_cross_encoder": used_cross,
    }


async def grade_short_answer_by_similarity(
    user_answer: str,
    correct_answer: str,
    grading_aliases: list[str] | None = None,
    *,
    stem: str = "",
    settings: Any | None = None,
) -> tuple[float, float]:
    """
    Returns:
        (earned_points, combined_similarity used for the decision curve)
    """
    bundle = await _short_answer_similarity_bundle(
        user_answer,
        correct_answer,
        grading_aliases,
        stem=stem,
        settings=settings,
    )
    policy: GradingPolicy = bundle["policy"]
    combined = float(bundle["combined"])
    return similarity_to_points(combined, policy), combined


async def short_answer_grading_preview(
    user_answer: str,
    correct_answer: str,
    grading_aliases: list[str] | None,
    *,
    stem: str = "",
    settings: Any | None = None,
) -> dict[str, Any]:
    """Admin diagnostic: similarity vs each reference + flags."""
    bundle = await _short_answer_similarity_bundle(
        user_answer,
        correct_answer,
        grading_aliases,
        stem=stem,
        settings=settings,
    )
    policy: GradingPolicy = bundle["policy"]
    best_cosine = float(bundle["best_cosine"])
    best_cross = float(bundle["best_cross"])
    combined = float(bundle["combined"])
    used_cross = bool(bundle["used_cross_encoder"])

    notes: list[str] = [
        f"Learnova Grading Model {policy.model_version}: bi-encoder cosine + three-zone scoring."
    ]
    if used_cross:
        notes.append(
            f"Cross-encoder blend active (weight={policy.cross_encoder_weight:.2f}, model from RERANKER_MODEL)."
        )
    else:
        notes.append("Cross-encoder disabled — set GRADING_CROSS_ENCODER_ENABLED=true after downloading the reranker.")

    notes.append("No generative LLM is used at grade time.")

    thresholds = {
        "partial_floor": policy.borderline_low,
        "full_credit": policy.full_credit,
        "cross_encoder_weight": policy.cross_encoder_weight if used_cross else 0.0,
        "model_version": policy.model_version,
    }

    pts = similarity_to_points(combined, policy)
    if combined < policy.borderline_low:
        notes.append("Combined similarity is below the partial-credit floor — 0 points.")
    elif combined < policy.full_credit:
        notes.append("Combined similarity is in the partial band — linear partial credit applies.")
    else:
        notes.append("Combined similarity meets the full-credit threshold.")

    if len(_normalized_aliases(grading_aliases)) == 0 and correct_answer.strip():
        notes.append("No admin-defined aliases — only the canonical answer is used as reference.")

    return {
        "sample_student_answer": user_answer,
        "best_cosine_similarity": round(best_cosine, 4),
        "best_cross_encoder_similarity": round(best_cross, 4) if used_cross else None,
        "best_combined_similarity": round(combined, 4),
        "points_if_graded_now": pts,
        "thresholds": thresholds,
        "per_reference": bundle["per_reference"],
        "notes": notes,
        "grading_model_version": policy.model_version,
    }


@dataclass
class QuestionGradingResult:
    question_id: str
    correct: bool  # True only for full credit (score >= max_score)
    score: float
    max_score: float = 1.0
    grading_method: str = "exact_match"
    similarity: float | None = None


@dataclass
class ConceptScore:
    concept_id: str
    score: float
    total: int

    @property
    def percentage(self) -> float:
        return round(self.score / self.total * 100, 1) if self.total else 0.0

    def to_dict(self) -> dict:
        return {"score": self.score, "total": self.total, "percentage": self.percentage}


def grade_mcq(user_answer: str, correct_answer: str) -> QuestionGradingResult:
    ok = user_answer.strip().upper() == correct_answer.strip().upper()
    pts = 1.0 if ok else 0.0
    return QuestionGradingResult(
        question_id="",
        correct=ok,
        score=pts,
        max_score=1.0,
        grading_method="exact_match",
        similarity=None,
    )


@dataclass
class GradeInput:
    question_id: str
    stem: str
    question_type: str
    correct_answer: str
    user_answer: str
    grading_aliases: list[str] | None = None


def _dot(a: list[float], b: list[float]) -> float:
    return float(sum(a[i] * b[i] for i in range(len(a))))


def _short_answer_result_from_similarity(
    question_id: str,
    combined: float,
    policy: GradingPolicy,
) -> QuestionGradingResult:
    points = similarity_to_points(combined, policy)
    full = points >= 1.0 - 1e-9
    method = "hybrid" if policy.cross_encoder_enabled else "embedding"
    return QuestionGradingResult(
        question_id=question_id,
        correct=full,
        score=points,
        max_score=1.0,
        grading_method=method,
        similarity=round(combined, 4),
    )


async def grade_questions_batch(
    items: list[GradeInput],
    settings: Any | None = None,
) -> list[QuestionGradingResult]:
    """
    Grade an entire exam attempt with minimal model calls:
    one bi-encoder batch for all short answers, and optionally one cross-encoder batch.
    """
    if not items:
        return []

    policy = _policy_from_settings(settings)
    results: list[QuestionGradingResult | None] = [None] * len(items)

    embed_jobs: list[dict[str, Any]] = []

    ce_queries: list[str] = []
    ce_passages: list[str] = []
    ce_jobs: list[tuple[int, int, int]] = []  # result_index, first_pair_idx, n_pairs

    for idx, item in enumerate(items):
        if item.question_type == "mcq":
            result = grade_mcq(item.user_answer, item.correct_answer)
            result.question_id = item.question_id
            results[idx] = result
            continue

        stripped_u = item.user_answer.strip()
        refs_rows = _reference_texts(item.correct_answer, item.grading_aliases)
        refs = [t for _, t in refs_rows]

        if not stripped_u:
            combined = 1.0 if not refs else 0.0
            results[idx] = _short_answer_result_from_similarity(item.question_id, combined, policy)
            continue

        embed_jobs.append(
            {
                "result_index": idx,
                "question_id": item.question_id,
                "refs_rows": refs_rows,
                "stem": item.stem,
                "stripped_u": stripped_u,
                "empty_refs": not refs,
            }
        )

        if policy.cross_encoder_enabled:
            from app.services.reranker import grading_query

            first = len(ce_queries)
            for ref in refs:
                ce_queries.append(grading_query(item.stem, ref))
                ce_passages.append(stripped_u)
            ce_jobs.append((idx, first, len(refs)))

    if embed_jobs:
        user_vecs = await embed_queries([str(j["stripped_u"]) for j in embed_jobs])
        flat_refs: list[str] = []
        for job in embed_jobs:
            if job["empty_refs"]:
                job["_ref_slice"] = (len(flat_refs), len(flat_refs) + 1)
                flat_refs.append(" ")
            else:
                refs = [t for _, t in job["refs_rows"]]
                job["_ref_slice"] = (len(flat_refs), len(flat_refs) + len(refs))
                flat_refs.extend(refs)
        ref_vecs = await embed_passages(flat_refs) if flat_refs else []

        for job, user_v in zip(embed_jobs, user_vecs):
            r0, r1 = job["_ref_slice"]
            ref_chunk = ref_vecs[r0:r1]
            if job["empty_refs"]:
                best_cosine = _dot(user_v, ref_chunk[0])
            else:
                best_cosine = max(_dot(user_v, rv) for rv in ref_chunk)

            refs = [t for _, t in job["refs_rows"]] if not job["empty_refs"] else []
            job["best_cosine"] = _apply_relevance_gate(
                best_cosine, str(job["stripped_u"]), refs, policy
            )
            if not policy.cross_encoder_enabled or job["empty_refs"]:
                results[int(job["result_index"])] = _short_answer_result_from_similarity(
                    str(job["question_id"]),
                    best_cosine,
                    policy,
                )

    if policy.cross_encoder_enabled and ce_queries:
        from app.services.reranker import normalize_reranker_score, score_query_passage_pairs

        try:
            raw_scores = await score_query_passage_pairs(ce_queries, ce_passages)
            norm = [normalize_reranker_score(s) for s in raw_scores]
            for result_index, first, n_pairs in ce_jobs:
                job = next(j for j in embed_jobs if j["result_index"] == result_index)
                slice_scores = norm[first : first + n_pairs]
                best_cross = max(slice_scores) if slice_scores else 0.0
                best_cosine = float(job["best_cosine"])
                combined = _blend_similarity(best_cosine, best_cross, policy.cross_encoder_weight)
                refs = [t for _, t in job["refs_rows"]] if not job["empty_refs"] else []
                combined = _apply_relevance_gate(
                    combined, str(job["stripped_u"]), refs, policy
                )
                results[result_index] = _short_answer_result_from_similarity(
                    str(job["question_id"]),
                    combined,
                    policy,
                )
        except Exception as exc:
            log.warning("Batch cross-encoder grading failed, using cosine only: %s", exc)
            for job in embed_jobs:
                if results[int(job["result_index"])] is None:
                    results[int(job["result_index"])] = _short_answer_result_from_similarity(
                        str(job["question_id"]),
                        float(job["best_cosine"]),
                        policy,
                    )

    out: list[QuestionGradingResult] = []
    for idx, item in enumerate(items):
        r = results[idx]
        if r is None:
            r = await grade_question(
                question_id=item.question_id,
                stem=item.stem,
                question_type=item.question_type,
                correct_answer=item.correct_answer,
                user_answer=item.user_answer,
                settings=settings,
                grading_aliases=item.grading_aliases,
            )
        out.append(r)
    return out


async def grade_question(
    *,
    question_id: str,
    stem: str,
    question_type: str,
    correct_answer: str,
    user_answer: str,
    settings: Any,
    grading_aliases: list[str] | None = None,
) -> QuestionGradingResult:
    batch = await grade_questions_batch(
        [
            GradeInput(
                question_id=question_id,
                stem=stem,
                question_type=question_type,
                correct_answer=correct_answer,
                user_answer=user_answer,
                grading_aliases=grading_aliases,
            )
        ],
        settings=settings,
    )
    return batch[0]


def compute_per_concept_scores(
    question_results: list[tuple[str | None, QuestionGradingResult]],
) -> dict[str, dict]:
    buckets: dict[str, ConceptScore] = {}

    for concept_id, result in question_results:
        key = str(concept_id) if concept_id else "__none__"
        if key not in buckets:
            buckets[key] = ConceptScore(concept_id=key, score=0.0, total=0)
        buckets[key].total += 1
        buckets[key].score += result.score

    return {k: v.to_dict() for k, v in buckets.items()}


def results_to_dict(results: list[QuestionGradingResult]) -> dict[str, dict]:
    return {
        r.question_id: {
            "correct": r.correct,
            "score": r.score,
            "max_score": r.max_score,
            "grading_method": r.grading_method,
            "similarity": r.similarity,
        }
        for r in results
    }
