# =============================================================================
#  gap_analyzer.py — Knowledge gap analysis for short-answer exam questions
#
#  After grading, this service takes all short-answer questions where the
#  student did not earn full credit and makes a single batched LLM call to
#  identify what the student covered vs what they missed, and explains the gap.
#
#  Designed to be called once per attempt, not per question, to minimise cost.
# =============================================================================

from __future__ import annotations

import json
import logging
from typing import Any

from app.services.study_generator import _llm_call, _parse

log = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are an educational feedback assistant.

You receive a JSON array of short-answer exam questions where a student did not earn full credit.
For each question compare the student's answer to the expected answer and identify the knowledge gap.

Return ONLY a valid JSON object with key "questions" containing an array.
Each item MUST have exactly these keys:
- "question_id": string — copy from input unchanged
- "covered_keywords": list of 2-4 short terms (1-3 words each) from the expected answer that are present in the student's answer; empty list if none
- "missing_keywords": list of 2-5 short terms (1-3 words each) from the expected answer that are completely absent from the student's answer
- "gap_explanation": one concise sentence (max 25 words) explaining what conceptual knowledge the student is missing

Rules:
- keywords must be short phrases, not full sentences
- gap_explanation must be specific to the content, not generic ("The student lacks..." is acceptable)
- Do not include question text or expected answer verbatim in keywords
- Output valid JSON only — no markdown fences, no extra keys"""


async def analyze_gaps(
    questions: list[dict[str, str]],
    settings: Any,
) -> list[dict]:
    """
    Batch-analyze missed short-answer questions in a single LLM call.

    Each input dict must have: question_id, question, expected_answer, student_answer.
    Returns list of dicts with: question_id, covered_keywords, missing_keywords, gap_explanation.
    Falls back to empty lists on failure so callers always get a result.
    """
    if not questions:
        return []

    user_content = json.dumps(questions, ensure_ascii=False)

    try:
        raw = await _llm_call(_SYSTEM_PROMPT, user_content, settings, num_predict=1200)
        parsed = _parse(raw)
        items = parsed.get("questions", [])

        result: list[dict] = []
        for item in items:
            if not isinstance(item, dict) or "question_id" not in item:
                continue
            result.append({
                "question_id": str(item.get("question_id", "")),
                "covered_keywords": [
                    str(k) for k in item.get("covered_keywords", [])
                    if isinstance(k, str) and k.strip()
                ][:5],
                "missing_keywords": [
                    str(k) for k in item.get("missing_keywords", [])
                    if isinstance(k, str) and k.strip()
                ][:6],
                "gap_explanation": str(item.get("gap_explanation", ""))[:250].strip(),
            })
        return result

    except Exception as exc:
        log.warning("Gap analysis LLM call failed: %s", exc)
        return [
            {
                "question_id": q["question_id"],
                "covered_keywords": [],
                "missing_keywords": [],
                "gap_explanation": "",
            }
            for q in questions
        ]
