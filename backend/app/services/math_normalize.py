"""Normalize LLM-produced LaTeX for flashcard math_content and inline math."""

from __future__ import annotations

import re

# Commands that indicate real math (not plain \text{word} labels).
_MATH_CMD = re.compile(
    r"\\(?:frac|sum|prod|int|sqrt|bar|hat|vec|dot|lim|log|sin|cos|tan|exp|inf|sup|min|max|"
    r"binom|partial|nabla|mathbb|mathrm|mathbf|left|right|to|epsilon|theta|alpha|beta|"
    r"gamma|delta|sigma|lambda|cdot|times|leq|geq|neq|approx|forall|exists|in|notin|begin)"
)

_PIECEWISE_IF_OTHERWISE = re.compile(
    r"^(.+?)\s+if\s+(.+)\s+([^\s]+)\s+otherwise\s*$",
    re.IGNORECASE | re.DOTALL,
)


def _plain_piecewise_body_to_cases(body: str) -> str | None:
    """Convert '1 if x > 0 0 otherwise' into a proper cases environment."""
    inner = re.sub(r"\s*&\s*", " ", body.strip())
    inner = re.sub(r",\s*(?=\S+\s+otherwise\b)", " ", inner, flags=re.IGNORECASE)
    m = _PIECEWISE_IF_OTHERWISE.match(inner)
    if not m:
        return None
    v1, cond, v2 = (g.strip() for g in m.groups())
    return (
        r"\begin{cases} "
        + f"{v1} & \\text{{if }} {cond} \\\\ "
        + f"{v2} & \\text{{otherwise}}"
        + r" \end{cases}"
    )


def fix_piecewise_latex(s: str) -> str:
    """Rewrite informal piecewise notation into KaTeX-safe \\begin{cases} blocks."""
    if not s or "if" not in s.lower():
        return s

    def _fix_cases_block(match: re.Match[str]) -> str:
        body = match.group(1).strip()
        if "\\\\" in body:
            return match.group(0)
        fixed = _plain_piecewise_body_to_cases(body)
        return fixed if fixed else match.group(0)

    out = re.sub(
        r"\\begin\{cases\}\s*(.*?)\s*\\end\{cases\}",
        _fix_cases_block,
        s,
        flags=re.DOTALL,
    )

    def _fix_brace_piecewise(match: re.Match[str]) -> str:
        lhs, body = match.group(1), match.group(2).strip()
        fixed = _plain_piecewise_body_to_cases(body)
        return f"{lhs}{fixed}" if fixed else match.group(0)

    out = re.sub(
        r"(\b[A-Za-z_][\w]*\s*\([^)]*\)\s*=\s*)\{\s*([^}]+)\s*\}",
        _fix_brace_piecewise,
        out,
    )
    return out


def is_real_math(expr: str) -> bool:
    stripped = re.sub(r"\\text\{[^}]*\}", "", expr).strip()
    if not stripped:
        return False
    return bool(_MATH_CMD.search(stripped) or re.search(r"[=+^_{}]|\d\s*[+\-*/=]", stripped))


def normalize_math_latex(expr: str) -> str:
    """
    Fix common LLM LaTeX issues before storage:
    - Bare formulas without $ delimiters get wrapped.
    - Odd $ counts get a leading or trailing $.
    - \\text{...} wrappers around full sentences are stripped for math-only fields.
    """
    s = (expr or "").strip()
    if not s:
        return s

    # JSON / Python escape repair
    s = s.replace("\\\\", "\\")

    # Whole string is \text{english} — not a formula
    if re.fullmatch(r"\\text\{[^{}]*\}", s):
        return ""

    # Unwrap accidental full \text{...} prefix on formulas
    s = re.sub(r"^\\text\{([^{}]*)\}\s*", r"\1 ", s)

    s = fix_piecewise_latex(s)

    dollar_count = s.count("$")

    if dollar_count == 0:
        if _MATH_CMD.search(s) or re.search(r"\^[{\d]|_[{\d]|\\to\b", s):
            return f"${s}$"
        return s

    if dollar_count % 2 == 1:
        if s.endswith("$") and not s.startswith("$"):
            s = "$" + s
        elif s.startswith("$") and not s.endswith("$"):
            s = s + "$"

    return s


def normalize_math_content_list(entries: list[str]) -> list[str]:
    out: list[str] = []
    for raw in entries:
        normalized = normalize_math_latex(str(raw).strip())
        if normalized and is_real_math(normalized):
            out.append(normalized)
    return out
