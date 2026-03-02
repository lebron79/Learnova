"""
Study material generation service — Phase 6.

Generates: chapter summaries, flashcards per concept, question bank.
Reuses the same OpenAI / Ollama dual-driver from concept_extractor.py.

All LLM calls enforce strict JSON via system prompts and response_format (OpenAI)
or Ollama's format=json. Responses are validated before persistence.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx

log = logging.getLogger(__name__)

SUMMARY_BATCH_CHARS = 8_000    # chars fed to LLM per summary call
CARDS_PER_CONCEPT   = 5        # flashcards to request per concept
QUESTIONS_PER_CONCEPT = 3      # questions per concept (mixed difficulty)


# ── Data containers ────────────────────────────────────────────────────────────

@dataclass
class GeneratedSummary:
    chapter_index: int
    chapter_title: str
    content: str
    key_points: list[str]


@dataclass
class GeneratedFlashcard:
    front: str
    back: str
    difficulty: str          # easy | medium | hard
    concept_name: str = ""
    math_content: list[str] = field(default_factory=list)   # LaTeX expressions
    figure_description: str = ""                            # describes any chart/curve
    chart_data: dict | None = None                          # structured chart data for rendering
    figure_ids: list[str] = field(default_factory=list)     # IDs of real extracted figures to show


@dataclass
class GeneratedQuestion:
    stem: str
    question_type: str   # mcq | short_answer
    options: dict[str, str] | None   # {"A":…,"B":…,"C":…,"D":…} or None
    answer: str
    explanation: str
    difficulty: str      # easy | medium | hard
    citations: list[str]
    concept_name: str = ""


@dataclass
class StudyMaterials:
    summaries: list[GeneratedSummary] = field(default_factory=list)
    flashcards: list[GeneratedFlashcard] = field(default_factory=list)
    questions: list[GeneratedQuestion] = field(default_factory=list)


# ── LLM driver helpers (mirrors concept_extractor pattern) ────────────────────

def _strip_fences(raw: str) -> str:
    return re.sub(r"```(?:json)?", "", raw).strip()


# LaTeX command prefixes that collide with JSON escape sequences.
# \frac → \f + rac,  \bar → \b + ar,  \text → \t + ext,  \theta → \t + heta
# \rho → \r + ho,  \right → \r + ight,  \nu → \n + u,  \nabla → \n + abla
_LATEX_CMDS = (
    # \f... commands
    'frac', 'forall', 'flat', 'frown',
    # \b... commands
    'bar', 'beta', 'binom', 'begin', 'boldsymbol', 'big', 'Big',
    'bigg', 'Bigg', 'bm', 'bf', 'bot', 'bullet',
    # \t... commands
    'text', 'theta', 'times', 'tau', 'tilde', 'to', 'top',
    'triangle', 'textrm', 'textbf', 'textit',
    # \r... commands
    'rho', 'right', 'rangle', 'rceil', 'rfloor', 'rm',
    # \n... commands
    'nabla', 'neq', 'neg', 'nu', 'newcommand', 'not', 'notin',
    'not', 'nleq', 'ngeq',
)


def _fix_raw_json_latex(raw: str) -> str:
    """
    Fix LaTeX commands in raw JSON strings BEFORE json.loads() corrupts them.

    Problem: LLMs write \\frac in JSON values.  JSON spec treats \\f as a
    form-feed escape, so json.loads() converts it to U+000C and the rest of
    the command ("rac") is left orphaned.

    Solution: scan the raw JSON string and double-escape any single-backslash
    followed by a known LaTeX command name, but ONLY when it's not already
    double-escaped.
    """
    # Build a single regex that matches \cmd for all known commands
    # Negative lookbehind avoids matching already-escaped \\cmd
    cmd_pattern = '|'.join(re.escape(c) for c in _LATEX_CMDS)
    pattern = r'(?<!\\)\\(' + cmd_pattern + r')'
    return re.sub(pattern, r'\\\\\1', raw)


def _fix_parsed_latex(obj: Any) -> Any:
    """
    Post-parse safety net: repair any control characters that slipped through
    the raw pre-processing.  Converts form-feed, backspace, tab, CR back to
    their backslash-letter forms.
    """
    if isinstance(obj, str):
        s = obj
        s = s.replace('\f', '\\f')
        s = s.replace('\b', '\\b')
        s = s.replace('\t', '\\t')
        s = s.replace('\r', '\\r')
        return s
    if isinstance(obj, list):
        return [_fix_parsed_latex(item) for item in obj]
    if isinstance(obj, dict):
        return {k: _fix_parsed_latex(v) for k, v in obj.items()}
    return obj


async def _llm_call(prompt_system: str, prompt_user: str, settings: Any) -> str:
    """Route to OpenAI or Ollama; return raw string."""
    if getattr(settings, "OPENAI_API_KEY", ""):
        return await _openai_call(prompt_system, prompt_user, settings)
    if getattr(settings, "OLLAMA_BASE_URL", ""):
        return await _ollama_call(prompt_system, prompt_user, settings)
    return "{}"


async def _openai_call(system: str, user: str, settings: Any) -> str:
    headers = {
        "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.OPENAI_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }
    base = getattr(settings, "OPENAI_BASE_URL", "https://api.openai.com/v1")
    async with httpx.AsyncClient(timeout=90) as client:
        r = await client.post(f"{base}/chat/completions", json=payload, headers=headers)
        r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


async def _ollama_call(system: str, user: str, settings: Any) -> str:
    payload = {
        "model": settings.OLLAMA_MODEL,
        "prompt": system + "\n\n" + user,
        "stream": False,
        "format": "json",
    }
    async with httpx.AsyncClient(timeout=180) as client:
        r = await client.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate", json=payload
        )
        r.raise_for_status()
    return r.json().get("response", "{}")


def _parse(raw: str) -> dict:
    try:
        cleaned = _strip_fences(raw)
        cleaned = _fix_raw_json_latex(cleaned)   # fix LaTeX BEFORE parsing
        data = json.loads(cleaned)
        return _fix_parsed_latex(data)            # safety net AFTER parsing
    except json.JSONDecodeError as e:
        log.warning("LLM returned invalid JSON (%.200s) — %s", raw, e)
        return {}


# ── Summary generation ─────────────────────────────────────────────────────────

_SUMMARY_SYSTEM = """\
You are an expert educational summariser. Given a course text excerpt, produce a
concise chapter summary as strict JSON — nothing else.

Rules:
- "title"      : short chapter/section title inferred from the content (≤ 8 words)
- "summary"    : 3–6 sentence paragraph summarising the key ideas
- "key_points" : list of 4–7 concise bullet-point takeaways (plain strings, no bullets)

Return ONLY valid JSON. No markdown fences.

{
  "title": "...",
  "summary": "...",
  "key_points": ["...", "..."]
}
"""


async def generate_summaries(
    chunks: list[Any],
    settings: Any,
) -> list[GeneratedSummary]:
    """Batch chunks → chapter summaries."""
    if not _llm_available(settings):
        log.info("No LLM configured — summary generation skipped.")
        return []

    summaries: list[GeneratedSummary] = []
    batch_text = ""
    batch_idx = 0

    async def _flush(text: str, idx: int) -> None:
        user = f"Course excerpt:\n\n{text}"
        try:
            raw = await _llm_call(_SUMMARY_SYSTEM, user, settings)
            data = _parse(raw)
            summaries.append(
                GeneratedSummary(
                    chapter_index=idx,
                    chapter_title=str(data.get("title", f"Chapter {idx + 1}")).strip(),
                    content=str(data.get("summary", "")).strip(),
                    key_points=[
                        str(p).strip()
                        for p in data.get("key_points", [])
                        if p
                    ],
                )
            )
        except Exception as exc:
            log.warning("Summary generation failed for batch %d: %s", idx, exc)

    for chunk in chunks:
        text = chunk.content or ""
        if len(batch_text) + len(text) > SUMMARY_BATCH_CHARS and batch_text:
            await _flush(batch_text, batch_idx)
            batch_idx += 1
            batch_text = ""
        batch_text += f"\n\n{text}"

    if batch_text:
        await _flush(batch_text, batch_idx)

    return summaries


# ── Flashcard generation ───────────────────────────────────────────────────────

_FLASHCARD_SYSTEM = f"""\
You are an expert educational flashcard creator.
Given a concept, produce exactly {CARDS_PER_CONCEPT} flashcards as strict JSON.

Rules for each flashcard:
- "front": a clear question in plain text (never include the answer).
- "back": a concise answer in PLAIN TEXT. Do NOT wrap text in \\text{{}}.
  If there is a formula, write it inline with $...$, for example:
  "The formula is $\\\\frac{{a}}{{b}}$."
  But for normal sentences just write plain text without LaTeX.
- "difficulty": "easy" | "medium" | "hard" — vary them.
- "math_content": a list of REAL math formulas ONLY.
  Each entry must be a LaTeX equation, NOT plain words.
  GOOD examples: ["\\\\frac{{1}}{{N}} \\\\sum_{{i=1}}^{{N}} x_i", "d(x,y) = \\\\sqrt{{\\\\sum (x_i - y_i)^2}}"]
  BAD examples (NEVER do this): ["\\\\text{{distance}}", "\\\\text{{n}}", "k", "clusters"]
  If the concept has no real math formulas, use an empty list [].
- "figure_description": one sentence describing a relevant graph/chart, or "".
- "has_figure": true if a graph/chart is relevant, false otherwise.

CRITICAL: In JSON, backslashes must be doubled. Write \\\\frac not \\frac.

Return ONLY valid JSON:
{{{{
  "flashcards": [
    {{{{
      "front": "...",
      "back": "...",
      "difficulty": "medium",
      "math_content": [],
      "figure_description": "",
      "has_figure": false
    }}}}
  ]
}}}}
"""


async def generate_flashcards(
    concepts: list[Any],              # Concept ORM objects
    evidence_map: dict[str, str],     # concept.name → evidence text
    settings: Any,
    figure_ocr_map: dict[str, str] | None = None,     # concept.name → figure OCR text
    figure_id_map: dict[str, list[str]] | None = None, # concept.name → list of figure UUIDs
) -> list[GeneratedFlashcard]:
    if not _llm_available(settings):
        log.info("No LLM configured — flashcard generation skipped.")
        return []

    flashcards: list[GeneratedFlashcard] = []

    for concept in concepts:
        evidence = evidence_map.get(concept.name, "")
        figure_ocr = (figure_ocr_map or {}).get(concept.name, "")
        concept_figure_ids = (figure_id_map or {}).get(concept.name, [])
        figure_section = (
            f"\nFigure/Chart OCR text extracted from the course PDF "
            f"(use this to describe the exact visual on the card — "
            f"reference axis labels and values you see in the text):\n{figure_ocr[:1000]}"
            if figure_ocr
            else ""
        )
        user = (
            f"Concept: {concept.name}\n"
            f"Description: {concept.description or 'N/A'}\n"
            f"Evidence from course: {evidence[:1000]}"
            f"{figure_section}"
        )
        try:
            raw = await _llm_call(_FLASHCARD_SYSTEM, user, settings)
            data = _parse(raw)
            for card in data.get("flashcards", []):
                front = str(card.get("front", "")).strip()
                back = str(card.get("back", "")).strip()
                diff = str(card.get("difficulty", "medium")).strip().lower()
                if diff not in ("easy", "medium", "hard"):
                    diff = "medium"
                math_content_raw = [
                    str(m).strip()
                    for m in card.get("math_content", [])
                    if m and str(m).strip()
                ]
                # Filter out plain-English junk: real math must have
                # a genuine LaTeX math command (\frac, \sum, \sqrt etc)
                # or contain operators/symbols.  \text{word} alone is NOT math.
                def _is_real_math(expr: str) -> bool:
                    # Strip outer \text{...} — if nothing remains, it's junk
                    stripped = re.sub(r'\\text\{[^}]*\}', '', expr).strip()
                    if not stripped:
                        return False
                    # Must have a real math operator/command/symbol
                    return bool(re.search(
                        r'\\(?:frac|sum|prod|int|sqrt|bar|hat|vec|dot|lim|log|sin|cos|tan|exp|inf|sup|min|max|binom|partial|nabla)'
                        r'|[=+^_{}]|\d.*[+\-*/=]',
                        expr
                    ))
                math_content = [m for m in math_content_raw if _is_real_math(m)]
                figure_description = str(
                    card.get("figure_description", "")
                ).strip()
                has_figure_flag = bool(card.get("has_figure", False))
                # Clean up back text: strip \text{...} wrappers around
                # plain English that the LLM sometimes adds
                if back.startswith('\\text{') and back.endswith('}'):
                    # Entire back is wrapped in \text{...}
                    back = back[6:-1]
                # Also handle nested \text{} fragments in the middle
                back = re.sub(
                    r'\\text\{([^}]+)\}',
                    r'\1',
                    back
                )
                # Strip literal \$ wrappers that LLM sometimes adds
                for old, new in [('\\$', '$'), ('\\$', '$')]:
                    back = back.replace(old, new)

                if front and back:
                    attach_ids = concept_figure_ids if (
                        concept_figure_ids and
                        (has_figure_flag or figure_description)
                    ) else []
                    flashcards.append(
                        GeneratedFlashcard(
                            front=front,
                            back=back,
                            difficulty=diff,
                            concept_name=concept.name,
                            math_content=math_content,
                            figure_description=figure_description,
                            chart_data=None,
                            figure_ids=attach_ids,
                        )
                    )
        except Exception as exc:
            log.warning("Flashcard generation failed for concept %r: %s", concept.name, exc)

    return flashcards


# ── Question generation ────────────────────────────────────────────────────────

_QUESTION_SYSTEM = f"""\
You are an expert exam question writer for an educational platform.
Given a concept and evidence from a course, produce exactly {QUESTIONS_PER_CONCEPT}
exam questions as strict JSON.

Rules:
- "stem"          : clear, unambiguous question text
- "question_type" : "mcq" or "short_answer"
- "options"       : for mcq only — object with exactly 4 keys: "A","B","C","D"
                    (null for short_answer)
- "answer"        : for mcq — "A","B","C","D"; for short_answer — concise answer text
- "explanation"   : 1–2 sentence explanation of why the answer is correct
- "difficulty"    : exactly one of: easy | medium | hard
- "citations"     : list of short verbatim excerpts (≤ 20 words each) from the evidence
                    that support the question/answer
- Mix difficulties across the {QUESTIONS_PER_CONCEPT} questions
- Return ONLY valid JSON. No markdown fences.

{{
  "questions": [
    {{
      "stem": "...",
      "question_type": "mcq",
      "options": {{"A": "...", "B": "...", "C": "...", "D": "..."}},
      "answer": "A",
      "explanation": "...",
      "difficulty": "medium",
      "citations": ["..."]
    }}
  ]
}}
"""


async def generate_questions(
    concepts: list[Any],
    evidence_map: dict[str, str],
    settings: Any,
) -> list[GeneratedQuestion]:
    if not _llm_available(settings):
        log.info("No LLM configured — question generation skipped.")
        return []

    questions: list[GeneratedQuestion] = []

    for concept in concepts:
        evidence = evidence_map.get(concept.name, "")
        user = (
            f"Concept: {concept.name}\n"
            f"Description: {concept.description or 'N/A'}\n"
            f"Evidence from course:\n{evidence[:1500]}"
        )
        try:
            raw = await _llm_call(_QUESTION_SYSTEM, user, settings)
            data = _parse(raw)
            for q in data.get("questions", []):
                stem = str(q.get("stem", "")).strip()
                qtype = str(q.get("question_type", "mcq")).strip().lower()
                if qtype not in ("mcq", "short_answer"):
                    qtype = "mcq"
                answer = str(q.get("answer", "")).strip()
                explanation = str(q.get("explanation", "")).strip()
                diff = str(q.get("difficulty", "medium")).strip().lower()
                if diff not in ("easy", "medium", "hard"):
                    diff = "medium"
                options_raw = q.get("options")
                options: dict[str, str] | None = None
                if qtype == "mcq" and isinstance(options_raw, dict):
                    options = {
                        k: str(v).strip()
                        for k, v in options_raw.items()
                        if k in ("A", "B", "C", "D")
                    }
                citations = [
                    str(c).strip()
                    for c in q.get("citations", [])
                    if c
                ]
                if stem and answer:
                    questions.append(
                        GeneratedQuestion(
                            stem=stem,
                            question_type=qtype,
                            options=options,
                            answer=answer,
                            explanation=explanation,
                            difficulty=diff,
                            citations=citations,
                            concept_name=concept.name,
                        )
                    )
        except Exception as exc:
            log.warning("Question generation failed for concept %r: %s", concept.name, exc)

    return questions


# ── Helper ─────────────────────────────────────────────────────────────────────

def _llm_available(settings: Any) -> bool:
    return bool(
        getattr(settings, "OPENAI_API_KEY", "") or
        getattr(settings, "OLLAMA_BASE_URL", "")
    )


def llm_model_name(settings: Any) -> str:
    if getattr(settings, "OPENAI_API_KEY", ""):
        return settings.OPENAI_MODEL
    if getattr(settings, "OLLAMA_BASE_URL", ""):
        return settings.OLLAMA_MODEL
    return "none"
