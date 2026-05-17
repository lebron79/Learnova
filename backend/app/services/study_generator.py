# =============================================================================
#  study_generator.py — Study material generation (Phase 6)
#
#  WHAT IT DOES:
#  From one endpoint (POST /study/generate/{document_id}), generates all three
#  types of study material using the LLM:
#    A) SUMMARIES   — chapter-level text summaries with key bullet points
#    B) FLASHCARDS  — front/back question-answer cards per concept
#    C) QUESTIONS   — MCQ and short-answer exam questions per concept
#
#  HOW EACH WORKS:
#
#  A — SUMMARIES:
#    - Groups chunks into sections of ~2,500 chars
#    - LLM generates: { title, summary (3-6 sentences), key_points[] (4-7 items) }
#    - Deduplication: if two summaries have Jaccard similarity >= 0.62, merge them
#    - Why Jaccard? It's fast and works on word sets (no embedding needed)
#
#  B — FLASHCARDS (5 per concept):
#    - Sends concept name + description + supporting chunk text to LLM
#    - LLM generates: { front, back, difficulty, math_content[], figure_description }
#    - LaTeX validation: rejects pseudo-math like \text{word} or bare variables
#    - Figure attachment: if concept has associated figures (via embedding search),
#      at least one flashcard gets figure_ids attached for display in frontend
#
#  C — QUESTIONS (3 per concept):
#    - LLM generates either: MCQ (4 choices A-D) or short_answer
#    - Each question has: stem, answer, explanation (1-2 sentences), citations
#    - Difficulty is distributed: easy / medium / hard
#    - Questions feed the exam question bank used by exams.py
#
#  LLM CONCURRENCY:
#    - OpenAI: up to 6 concurrent calls (_concurrency_limit returns 6)
#    - Ollama: 1 sequential call (local inference can't parallelize effectively)
#
#  CALLED FROM:
#    backend/app/routers/study.py → POST /study/generate/{document_id}
# =============================================================================

from __future__ import annotations

import json
import logging
import re
import asyncio
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx

from app.services.llm_usage import LLMAuditContext, persist_llm_usage
from app.services.math_normalize import normalize_math_content_list

log = logging.getLogger(__name__)

# ── Key constants ────────────────────────────────────────────────────────────
SUMMARY_BATCH_CHARS   = 2_500  # Max chars per LLM summary call (keeps responses focused)
SUMMARY_MIN_BATCH_CHARS = 1_000 # Don't summarize very short sections (not enough content)
CARDS_PER_CONCEPT     = 5      # Flashcards generated per concept (5 × n_concepts total)
QUESTIONS_PER_CONCEPT = 3      # Questions generated per concept (3 × n_concepts total)


def _concurrency_limit(settings: Any) -> int:
    """
    Ollama runs one inference at a time on consumer hardware — queuing more
    requests in parallel does not help and adds overhead.  OpenAI supports
    real concurrency so we use a higher limit there.
    """
    if getattr(settings, "OPENAI_API_KEY", ""):
        return 6
    return 1  # Ollama: true serial is fastest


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


async def _openai_call(system: str, user: str, settings: Any) -> tuple[str, dict[str, Any]]:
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
    data = r.json()
    content = data["choices"][0]["message"]["content"]
    usage_raw = data.get("usage") or {}
    usage = {
        "prompt_tokens": usage_raw.get("prompt_tokens"),
        "completion_tokens": usage_raw.get("completion_tokens"),
        "total_tokens": usage_raw.get("total_tokens"),
    }
    return content, usage


async def _ollama_call(system: str, user: str, settings: Any, *, num_predict: int = 1200) -> tuple[str, dict[str, Any]]:
    """
    Call Ollama with speed-optimised options for local inference:
      - system / prompt separated (cleaner role handling for instruct models)
      - num_predict caps output tokens — prevents the model rambling past the JSON
      - num_ctx sized to the actual input so Ollama doesn't allocate a 32K KV cache
      - temperature 0.1 — more deterministic, slightly faster sampling
      - top_k 20 — smaller candidate pool, faster token selection
    """
    # Estimate input tokens (~4 chars per token) and add headroom
    input_tokens = (len(system) + len(user)) // 4 + 64
    num_ctx = max(1024, min(4096, input_tokens + num_predict + 128))

    payload = {
        "model": settings.OLLAMA_MODEL,
        "system": system,
        "prompt": user,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0.1,
            "num_predict": num_predict,
            "num_ctx": num_ctx,
            "top_k": 20,
        },
    }
    async with httpx.AsyncClient(timeout=180) as client:
        r = await client.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate", json=payload
        )
        r.raise_for_status()
    data = r.json()
    text = data.get("response", "{}")
    pe = data.get("prompt_eval_count")
    ce = data.get("eval_count")
    usage: dict[str, Any] = {}
    if pe is not None:
        usage["prompt_tokens"] = int(pe)
    if ce is not None:
        usage["completion_tokens"] = int(ce)
    if not usage:
        usage["prompt_tokens"] = (len(system) + len(user)) // 4
        usage["completion_tokens"] = max(1, len(text) // 4)
    pt = usage.get("prompt_tokens") or 0
    ct = usage.get("completion_tokens") or 0
    usage["total_tokens"] = pt + ct
    return text, usage


async def _llm_call(
    prompt_system: str,
    prompt_user: str,
    settings: Any,
    *,
    num_predict: int = 1200,
    audit: LLMAuditContext | None = None,
    operation: str = "llm",
) -> str:
    """Route to OpenAI or Ollama; return raw string."""
    if getattr(settings, "OPENAI_API_KEY", ""):
        content, usage = await _openai_call(prompt_system, prompt_user, settings)
        if audit:
            await persist_llm_usage(
                audit.db,
                user_id=audit.user_id,
                document_id=audit.document_id,
                operation=operation,
                provider="openai",
                model=getattr(settings, "OPENAI_MODEL", None),
                prompt_tokens=usage.get("prompt_tokens"),
                completion_tokens=usage.get("completion_tokens"),
                total_tokens=usage.get("total_tokens"),
            )
        return content
    if getattr(settings, "OLLAMA_BASE_URL", ""):
        content, usage = await _ollama_call(
            prompt_system, prompt_user, settings, num_predict=num_predict
        )
        if audit:
            await persist_llm_usage(
                audit.db,
                user_id=audit.user_id,
                document_id=audit.document_id,
                operation=operation,
                provider="ollama",
                model=getattr(settings, "OLLAMA_MODEL", None),
                prompt_tokens=usage.get("prompt_tokens"),
                completion_tokens=usage.get("completion_tokens"),
                total_tokens=usage.get("total_tokens"),
            )
        return content
    return "{}"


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
- Focus only on the provided excerpt, not generic background.
- Avoid repeating content that would fit another section.
- Prefer concrete details (definitions, formulas, algorithm steps, constraints).
- Do not produce boilerplate intros like "X is an algorithm..." unless the excerpt is truly introductory.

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
    audit: LLMAuditContext | None = None,
) -> list[GeneratedSummary]:
    """Batch chunks into section-sized windows → summaries."""
    if not _llm_available(settings):
        log.info("No LLM configured — summary generation skipped.")
        return []

    async def _flush(text: str, idx: int, sem: asyncio.Semaphore) -> GeneratedSummary | None:
        user = f"Course excerpt:\n\n{text}"
        try:
            async with sem:
                raw = await _llm_call(
                    _SUMMARY_SYSTEM,
                    user,
                    settings,
                    num_predict=700,
                    audit=audit,
                    operation="summary",
                )
            data = _parse(raw)
            return GeneratedSummary(
                chapter_index=idx,
                chapter_title=str(data.get("title", f"Chapter {idx + 1}")).strip(),
                content=str(data.get("summary", "")).strip(),
                key_points=[
                    str(p).strip()
                    for p in data.get("key_points", [])
                    if p
                ],
            )
        except Exception as exc:
            log.warning("Summary generation failed for batch %d: %s", idx, exc)
            return None

    def _split_oversized_text(text: str, limit: int) -> list[str]:
        if len(text) <= limit:
            return [text]
        parts: list[str] = []
        buf = ""
        for para in text.split("\n\n"):
            cand = f"{buf}\n\n{para}" if buf else para
            if len(cand) <= limit:
                buf = cand
            else:
                if buf:
                    parts.append(buf.strip())
                if len(para) <= limit:
                    buf = para
                else:
                    # Hard split very large paragraph
                    for i in range(0, len(para), limit):
                        parts.append(para[i:i + limit].strip())
                    buf = ""
        if buf.strip():
            parts.append(buf.strip())
        return [p for p in parts if p]

    sections: list[str] = []
    current = ""
    current_heading: str | None = None

    for chunk in chunks:
        text = (chunk.content or "").strip()
        if not text:
            continue
        heading = getattr(chunk, "heading", None)
        heading_changed = bool(heading and heading != current_heading)

        if heading_changed and len(current) >= SUMMARY_MIN_BATCH_CHARS:
            sections.append(current.strip())
            current = ""
        current_heading = heading or current_heading

        piece = text
        candidate = f"{current}\n\n{piece}" if current else piece
        if len(candidate) <= SUMMARY_BATCH_CHARS:
            current = candidate
            continue

        if current:
            sections.append(current.strip())
            current = ""
        for sub in _split_oversized_text(piece, SUMMARY_BATCH_CHARS):
            if len(sub) >= SUMMARY_MIN_BATCH_CHARS:
                sections.append(sub)
            else:
                current = f"{current}\n\n{sub}".strip() if current else sub
                if len(current) >= SUMMARY_BATCH_CHARS:
                    sections.append(current.strip())
                    current = ""

    if current.strip():
        sections.append(current.strip())

    # Fallback: ensure at least one section if all chunks were tiny.
    if not sections:
        merged = "\n\n".join((c.content or "").strip() for c in chunks if (c.content or "").strip())
        if merged.strip():
            sections.append(merged[:SUMMARY_BATCH_CHARS])

    sem = asyncio.Semaphore(_concurrency_limit(settings))
    results = await asyncio.gather(*[_flush(section, i, sem) for i, section in enumerate(sections)])
    summaries = [r for r in results if r is not None]

    def _norm_tokens(s: str) -> set[str]:
        words = re.sub(r"[^a-z0-9 ]", " ", s.lower()).split()
        return {w for w in words if len(w) >= 4}

    def _jaccard(a: set[str], b: set[str]) -> float:
        if not a or not b:
            return 0.0
        inter = len(a & b)
        union = len(a | b)
        return inter / union if union else 0.0

    # De-duplicate repetitive summaries (common with smaller local models).
    deduped: list[GeneratedSummary] = []
    for s in summaries:
        s_tokens = _norm_tokens((s.chapter_title or "") + " " + (s.content or ""))
        is_dup = False
        for kept in deduped:
            k_tokens = _norm_tokens((kept.chapter_title or "") + " " + (kept.content or ""))
            if _jaccard(s_tokens, k_tokens) >= 0.62:
                is_dup = True
                break
        if not is_dup:
            deduped.append(s)

    # Reindex after filtering duplicates.
    for i, s in enumerate(deduped):
        s.chapter_index = i

    return deduped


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
- "math_content": a list of REAL math formulas ONLY (max 2 per card).
  Each entry must be ONE formula wrapped in $...$ — no English words outside the delimiters.
  GOOD: ["$f: \\\\mathbb{{R}}^n \\\\to \\\\mathbb{{R}}$", "$\\\\|f(x)-g(x)|<\\\\epsilon$"]
  Piecewise functions MUST use \\\\begin{{cases}}...\\\\end{{cases}} with \\\\ and &:
  GOOD: ["$f(x)=\\\\begin{{cases}} 1 & \\\\text{{if }} x>0 \\\\\\\\ 0 & \\\\text{{otherwise}} \\\\end{{cases}}$"]
  BAD: ["$f(x) = {{ 1 if x > 0 0 otherwise }}$", "f: \\\\mathbb{{R}}^n \\\\to \\\\mathbb{{R}}$ where K is compact"]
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
    audit: LLMAuditContext | None = None,
) -> list[GeneratedFlashcard]:
    if not _llm_available(settings):
        log.info("No LLM configured — flashcard generation skipped.")
        return []

    flashcards: list[GeneratedFlashcard] = []

    sem = asyncio.Semaphore(_concurrency_limit(settings))

    async def _generate_for_concept(concept: Any) -> list[GeneratedFlashcard]:
        local_cards: list[GeneratedFlashcard] = []
        figure_attached_count = 0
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
            async with sem:
                raw = await _llm_call(
                    _FLASHCARD_SYSTEM,
                    user,
                    settings,
                    num_predict=1200,
                    audit=audit,
                    operation="flashcards",
                )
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
                math_content = normalize_math_content_list(math_content_raw)[:2]
                figure_description = str(
                    card.get("figure_description", "")
                ).strip()
                has_figure_flag = bool(card.get("has_figure", False))
                if back.startswith('\\text{') and back.endswith('}'):
                    back = back[6:-1]
                back = re.sub(r'\\text\{([^}]+)\}', r'\1', back)
                for old, new in [(r"\\$", "$"), (r"\$", "$")]:
                    back = back.replace(old, new)
                # Drop math_content entries duplicated in back (avoid double render)
                if back and math_content:
                    math_content = [
                        m for m in math_content
                        if m.replace("$", "").strip() not in back.replace("$", "")
                    ]

                if front and back:
                    # Only attach a course figure when the card is figure-related — not on
                    # every card for the concept (avoids the same image on all 5 cards).
                    attach_ids: list[str] = []
                    if concept_figure_ids and (
                        has_figure_flag
                        or figure_description
                        or (figure_attached_count == 0 and len(concept_figure_ids) == 1)
                    ):
                        idx = min(figure_attached_count, len(concept_figure_ids) - 1)
                        attach_ids = [concept_figure_ids[idx]]
                        figure_attached_count += 1
                    local_cards.append(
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
        return local_cards

    batches = await asyncio.gather(*[_generate_for_concept(c) for c in concepts])
    for b in batches:
        flashcards.extend(b)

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
    audit: LLMAuditContext | None = None,
) -> list[GeneratedQuestion]:
    if not _llm_available(settings):
        log.info("No LLM configured — question generation skipped.")
        return []

    questions: list[GeneratedQuestion] = []

    sem = asyncio.Semaphore(_concurrency_limit(settings))

    async def _generate_for_concept(concept: Any) -> list[GeneratedQuestion]:
        local_questions: list[GeneratedQuestion] = []
        evidence = evidence_map.get(concept.name, "")
        user = (
            f"Concept: {concept.name}\n"
            f"Description: {concept.description or 'N/A'}\n"
            f"Evidence from course:\n{evidence[:1500]}"
        )
        try:
            async with sem:
                raw = await _llm_call(
                    _QUESTION_SYSTEM,
                    user,
                    settings,
                    num_predict=1400,
                    audit=audit,
                    operation="questions",
                )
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
                    local_questions.append(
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
        return local_questions

    batches = await asyncio.gather(*[_generate_for_concept(c) for c in concepts])
    for b in batches:
        questions.extend(b)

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
