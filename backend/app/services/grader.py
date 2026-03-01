"""
Grading service — Phase 8: Grading System

Grading logic
─────────────
  MCQ          : exact match (case-insensitive letter comparison)
  Short answer : embedding cosine similarity
                  ≥ CORRECT_THRESHOLD  → correct  (1 pt)
                  ≥ BORDERLINE_LOW     → borderline → LLM judge
                  <  BORDERLINE_LOW    → incorrect (0 pt)
  LLM judge    : binary correct/incorrect call for borderline short answers

Per-concept scoring
───────────────────
  Returns a dict {concept_id_str: {score, total, percentage}}
  Questions with no concept are bucketed under key "__none__".

Data shapes
───────────
  per_question_results:
    {
      "<question_id>": {
        "correct": true | false,
        "score": 1 | 0,
        "max_score": 1,
        "grading_method": "exact_match" | "embedding" | "llm_judge",
        "similarity": 0.87 | null   // float for short_answer, null for mcq
      }
    }

  per_concept_scores:
    {
      "<concept_id | '__none__'>": {
        "score": 3,
        "total": 5,
        "percentage": 60.0
      }
    }
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.services.embedding import embed_passages

log = logging.getLogger(__name__)

# ── Thresholds ─────────────────────────────────────────────────────────────────

CORRECT_THRESHOLD: float = 0.82   # cosine similarity → mark as correct
BORDERLINE_LOW:    float = 0.60   # below this → wrong; between → LLM judge


# ── Result types ───────────────────────────────────────────────────────────────

@dataclass
class QuestionGradingResult:
    question_id: str
    correct: bool
    score: int           # 0 or 1
    max_score: int = 1
    grading_method: str = "exact_match"   # exact_match | embedding | llm_judge
    similarity: float | None = None


@dataclass
class ConceptScore:
    concept_id: str      # UUID string or "__none__"
    score: int
    total: int

    @property
    def percentage(self) -> float:
        return round(self.score / self.total * 100, 1) if self.total else 0.0

    def to_dict(self) -> dict:
        return {"score": self.score, "total": self.total, "percentage": self.percentage}


# ── MCQ grading ────────────────────────────────────────────────────────────────

def grade_mcq(user_answer: str, correct_answer: str) -> QuestionGradingResult:
    """
    Exact match after stripping whitespace + upper-casing.
    Works for single-letter MCQ keys ("A", "B", "C", "D") and full-text keys.
    """
    correct = user_answer.strip().upper() == correct_answer.strip().upper()
    return QuestionGradingResult(
        question_id="",
        correct=correct,
        score=1 if correct else 0,
        grading_method="exact_match",
        similarity=None,
    )


# ── Embedding grading ──────────────────────────────────────────────────────────

async def grade_short_answer_embedding(
    user_answer: str,
    correct_answer: str,
) -> tuple[bool, float]:
    """
    Embed both answers (as queries so both use the 'query:' prefix for fair comparison)
    and compute cosine similarity (dot product — vectors are already normalised).
    Returns (is_correct, similarity_score).
    """
    vecs = await embed_passages([user_answer, correct_answer])
    # dot product of two normalised vectors == cosine similarity
    sim = float(sum(a * b for a, b in zip(vecs[0], vecs[1])))
    is_correct = sim >= CORRECT_THRESHOLD
    return is_correct, sim


# ── LLM judge for borderline cases ────────────────────────────────────────────

_JUDGE_SYSTEM = """\
You are a strict but fair academic grader.
Your task: decide if a student's answer is CORRECT or INCORRECT for a given exam question.
Be lenient with phrasing, synonyms, and word order — award credit if the core idea is right.
Return ONLY valid JSON: {"correct": true} or {"correct": false}. No explanation."""

_JUDGE_USER = """\
Question: {stem}

Correct answer: {correct_answer}

Student's answer: {user_answer}

Is the student's answer correct?"""


def _strip_json(raw: str) -> str:
    return re.sub(r"```(?:json)?", "", raw).strip()


async def _llm_judge(
    stem: str,
    user_answer: str,
    correct_answer: str,
    settings: Any,
) -> bool:
    """
    Call OpenAI or Ollama to adjudicate a borderline short answer.
    Falls back to False (wrong) on any error.
    """
    user_msg = _JUDGE_USER.format(
        stem=stem,
        correct_answer=correct_answer,
        user_answer=user_answer,
    )

    # OpenAI path
    if settings.OPENAI_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"{settings.OPENAI_BASE_URL}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                    json={
                        "model": settings.OPENAI_MODEL,
                        "messages": [
                            {"role": "system", "content": _JUDGE_SYSTEM},
                            {"role": "user",   "content": user_msg},
                        ],
                        "response_format": {"type": "json_object"},
                        "temperature": 0,
                        "max_tokens": 20,
                    },
                )
            resp.raise_for_status()
            raw = resp.json()["choices"][0]["message"]["content"]
            return bool(json.loads(_strip_json(raw)).get("correct", False))
        except Exception as exc:
            log.warning("LLM judge (OpenAI) failed: %s", exc)

    # Ollama path
    if settings.OLLAMA_BASE_URL:
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"{settings.OLLAMA_BASE_URL}/api/chat",
                    json={
                        "model": settings.OLLAMA_MODEL,
                        "messages": [
                            {"role": "system", "content": _JUDGE_SYSTEM},
                            {"role": "user",   "content": user_msg},
                        ],
                        "format": "json",
                        "stream": False,
                        "options": {"temperature": 0},
                    },
                )
            resp.raise_for_status()
            raw = resp.json()["message"]["content"]
            return bool(json.loads(_strip_json(raw)).get("correct", False))
        except Exception as exc:
            log.warning("LLM judge (Ollama) failed: %s", exc)

    # No LLM available — default to wrong
    return False


# ── Unified grade_question dispatcher ─────────────────────────────────────────

async def grade_question(
    *,
    question_id: str,
    stem: str,
    question_type: str,
    correct_answer: str,
    user_answer: str,
    settings: Any,
) -> QuestionGradingResult:
    """
    Grade a single question and return a QuestionGradingResult.
    Dispatches to the appropriate grading method based on question_type.
    """
    if question_type == "mcq":
        result = grade_mcq(user_answer, correct_answer)
        result.question_id = question_id
        return result

    # short_answer: embedding similarity first
    is_correct, sim = await grade_short_answer_embedding(user_answer, correct_answer)
    method = "embedding"

    if not is_correct and sim >= BORDERLINE_LOW:
        # Borderline: escalate to LLM judge
        log.debug("Borderline short answer (sim=%.3f) — calling LLM judge", sim)
        llm_correct = await _llm_judge(stem, user_answer, correct_answer, settings)
        if llm_correct:
            is_correct = True
        method = "llm_judge"

    return QuestionGradingResult(
        question_id=question_id,
        correct=is_correct,
        score=1 if is_correct else 0,
        max_score=1,
        grading_method=method,
        similarity=round(sim, 4),
    )


# ── Per-concept aggregation ────────────────────────────────────────────────────

def compute_per_concept_scores(
    question_results: list[tuple[str | None, QuestionGradingResult]],
) -> dict[str, dict]:
    """
    Aggregate per-question scores into per-concept buckets.

    Args:
        question_results: list of (concept_id_or_None, QuestionGradingResult)

    Returns:
        dict mapping concept_id_str → {"score": int, "total": int, "percentage": float}
    """
    buckets: dict[str, ConceptScore] = {}

    for concept_id, result in question_results:
        key = str(concept_id) if concept_id else "__none__"
        if key not in buckets:
            buckets[key] = ConceptScore(concept_id=key, score=0, total=0)
        buckets[key].total += 1
        buckets[key].score += result.score

    return {k: v.to_dict() for k, v in buckets.items()}


# ── Serialise results for JSONB storage ───────────────────────────────────────

def results_to_dict(results: list[QuestionGradingResult]) -> dict[str, dict]:
    """Convert list[QuestionGradingResult] → {question_id: {...}} for JSONB."""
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
