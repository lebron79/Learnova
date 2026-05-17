from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass

import httpx

from app.config import Settings


@dataclass
class AutoReviewResult:
    points_awarded: int
    max_points: int
    is_correct: bool
    feedback: str | None


_SYSTEM_PROMPT = """You are an expert educational evaluator.
You receive a flashcard front (question/term) and back (answer/definition).
Evaluate answer quality for factual correctness and pedagogical usefulness.
Return ONLY strict JSON with keys:
- points_awarded: integer between 0 and max_points
- is_correct: boolean
- feedback: short one-sentence rationale
Do not add markdown or extra keys.
"""


def _extract_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("{") and text.endswith("}"):
        return json.loads(text)

    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        raise ValueError("No JSON object found in model output")
    return json.loads(match.group(0))


def _extract_retry_after_seconds(response: httpx.Response) -> float | None:
    header_value = response.headers.get("retry-after")
    if header_value:
        try:
            seconds = float(header_value)
            if seconds > 0:
                return seconds
        except ValueError:
            pass

    try:
        payload = response.json()
    except Exception:
        payload = None

    message = ""
    if isinstance(payload, dict):
        err = payload.get("error")
        if isinstance(err, dict):
            maybe_msg = err.get("message")
            if isinstance(maybe_msg, str):
                message = maybe_msg
        elif isinstance(err, str):
            message = err

    if message:
        match = re.search(r"try again in\s*([0-9]+(?:\.[0-9]+)?)s", message, flags=re.IGNORECASE)
        if match:
            try:
                seconds = float(match.group(1))
                if seconds > 0:
                    return seconds
            except ValueError:
                pass

    return None


async def groq_auto_review_flashcard(
    *,
    settings: Settings,
    front: str,
    back: str,
    max_points: int,
) -> AutoReviewResult:
    if not settings.GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY is not configured.")

    user_prompt = (
        f"max_points={max_points}\n"
        f"front={front}\n"
        f"back={back}\n"
    )

    payload = {
        "model": settings.GROQ_MODEL,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "response_format": {"type": "json_object"},
    }

    headers = {
        "Authorization": f"Bearer {settings.GROQ_API_KEY}",
        "Content-Type": "application/json",
    }

    max_attempts = 5
    async with httpx.AsyncClient(timeout=60) as client:
        for attempt in range(max_attempts):
            response = await client.post(
                f"{settings.GROQ_BASE_URL}/chat/completions",
                json=payload,
                headers=headers,
            )

            if response.status_code == 429 and attempt < (max_attempts - 1):
                retry_after = _extract_retry_after_seconds(response)
                fallback = min(2 ** attempt, 8)
                wait_seconds = max(1.0, retry_after or fallback)
                await asyncio.sleep(wait_seconds)
                continue

            response.raise_for_status()
            data = response.json()
            break

    content = (
        data.get("choices", [{}])[0]
        .get("message", {})
        .get("content", "")
    )
    parsed = _extract_json(content)

    points_awarded = int(parsed.get("points_awarded", 0))
    is_correct = bool(parsed.get("is_correct", False))
    feedback = parsed.get("feedback")
    if isinstance(feedback, str):
        feedback = feedback.strip() or None
    else:
        feedback = None

    points_awarded = max(0, min(max_points, points_awarded))

    return AutoReviewResult(
        points_awarded=points_awarded,
        max_points=max_points,
        is_correct=is_correct,
        feedback=feedback,
    )
