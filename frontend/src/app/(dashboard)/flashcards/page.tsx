"use client";

import { LearningPageHeader, learningMainClass, studyPrimaryButtonClass } from "@/components/learning-shell";
import { cn } from "@/lib/utils";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Cookies from "js-cookie";
import katex from "katex";
import "katex/dist/katex.min.css";
import {
  LineChart, Line, BarChart, Bar, ScatterChart, Scatter,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
} from "recharts";
import {
  ArrowLeft,
  BookOpen,
  BrainCircuit,
  ChevronLeft,
  ChevronRight,
  Expand,
  Image,
  Layers,
  Loader2,
  RotateCcw,
  Sparkles,
  Sigma,
  BarChart2,
  X,
} from "lucide-react";
import { documentsApi, studyApi, BASE_URL } from "@/lib/api";
import { getTranslationParams } from "@/lib/language";
import {
  Difficulty,
  DocumentOut,
  FlashcardListResponse,
  FlashcardOut,
  GenerationResponse,
  ChartData,
} from "@/types";

// ── Difficulty badge ───────────────────────────────────────────────────────────

// ── Authenticated image component ────────────────────────────────────────────
// Fetches a protected figure image using Bearer token and renders as blob URL.
function AuthImage({ figureId, alt }: { figureId: string; alt: string }) {
  const [src, setSrc] = useState<string | null>(null);
  const [errored, setErrored] = useState(false);
  const [retries, setRetries] = useState(0);

  useEffect(() => {
    let url: string | null = null;
    const token = Cookies.get("access_token");
    if (!token) { setErrored(true); return; }

    fetch(`${BASE_URL}/api/v1/documents/figures/${figureId}`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) => {
        if (!res.ok) throw new Error(`fetch failed: ${res.status}`);
        return res.blob();
      })
      .then((blob) => {
        if (blob.size === 0) throw new Error("empty blob");
        url = URL.createObjectURL(blob);
        setSrc(url);
      })
      .catch(() => {
        if (retries < 2) {
          // retry once after 1 s in case the server is still writing the file
          setTimeout(() => setRetries((r) => r + 1), 1000);
        } else {
          setErrored(true);
        }
      });

    return () => { if (url) URL.revokeObjectURL(url); };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [figureId, retries]);

  if (errored) return null;
  if (!src) {
    return (
      <div className="w-full h-32 flex items-center justify-center rounded-lg bg-white/5 animate-pulse">
        <span className="text-[11px] text-white/30">Loading figure…</span>
      </div>
    );
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt={alt}
      className="w-full max-h-72 object-contain rounded-lg border border-white/10"
      style={{ background: "rgba(0,0,0,0.35)" }}
    />
  );
}

// ── Chart renderer ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
const CHART_COLORS = ["#818cf8", "#34d399", "#f472b6", "#fbbf24"];

function ChartRenderer({ chartData }: { chartData: ChartData }) {
  const tooltipStyle = {
    background: "rgba(15,15,40,0.95)",
    border: "1px solid rgba(99,102,241,0.4)",
    borderRadius: 8,
    color: "#e0e7ff",
    fontSize: 12,
  };
  const axisTickProps = { fill: "rgba(255,255,255,0.45)", fontSize: 10 };
  const gridProps = { strokeDasharray: "3 3", stroke: "rgba(255,255,255,0.08)" };

  if (chartData.chart_type === "scatter") {
    return (
      <ResponsiveContainer width="100%" height={190}>
        <ScatterChart margin={{ top: 8, right: 8, left: -10, bottom: 20 }}>
          <CartesianGrid {...gridProps} />
          <XAxis
            dataKey="x" name={chartData.x_label} type="number"
            tick={axisTickProps}
            label={{ value: chartData.x_label, position: "insideBottom", fill: "rgba(255,255,255,0.35)", fontSize: 10, dy: 14 }}
          />
          <YAxis dataKey="y" name={chartData.y_label} tick={axisTickProps} />
          <Tooltip contentStyle={tooltipStyle} cursor={{ strokeDasharray: "3 3" }} />
          <Legend wrapperStyle={{ fontSize: 11, color: "rgba(255,255,255,0.6)" }} />
          {chartData.datasets.map((ds, i) => (
            <Scatter key={i} name={ds.label} data={ds.data} fill={CHART_COLORS[i % CHART_COLORS.length]} />
          ))}
        </ScatterChart>
      </ResponsiveContainer>
    );
  }

  // Merge all datasets into a single data array keyed by x for line/bar
  const allX = Array.from(
    new Set(chartData.datasets.flatMap((ds) => ds.data.map((p) => p.x)))
  );
  const merged = allX.map((xVal) => {
    const obj: Record<string, number | string> = { x: xVal };
    chartData.datasets.forEach((ds) => {
      const pt = ds.data.find((p) => p.x === xVal);
      obj[ds.label] = pt?.y ?? 0;
    });
    return obj;
  });

  if (chartData.chart_type === "bar") {
    return (
      <ResponsiveContainer width="100%" height={190}>
        <BarChart data={merged} margin={{ top: 8, right: 8, left: -10, bottom: 20 }}>
          <CartesianGrid {...gridProps} />
          <XAxis
            dataKey="x" tick={axisTickProps}
            label={{ value: chartData.x_label, position: "insideBottom", fill: "rgba(255,255,255,0.35)", fontSize: 10, dy: 14 }}
          />
          <YAxis
            tick={axisTickProps}
            label={{ value: chartData.y_label, angle: -90, position: "insideLeft", fill: "rgba(255,255,255,0.35)", fontSize: 10 }}
          />
          <Tooltip contentStyle={tooltipStyle} />
          <Legend wrapperStyle={{ fontSize: 11, color: "rgba(255,255,255,0.6)" }} />
          {chartData.datasets.map((ds, i) => (
            <Bar key={i} dataKey={ds.label} fill={CHART_COLORS[i % CHART_COLORS.length]} radius={[3, 3, 0, 0]} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    );
  }

  // Default: line chart
  return (
    <ResponsiveContainer width="100%" height={190}>
      <LineChart data={merged} margin={{ top: 8, right: 8, left: -10, bottom: 20 }}>
        <CartesianGrid {...gridProps} />
        <XAxis
          dataKey="x" tick={axisTickProps}
          label={{ value: chartData.x_label, position: "insideBottom", fill: "rgba(255,255,255,0.35)", fontSize: 10, dy: 14 }}
        />
        <YAxis
          tick={axisTickProps}
          label={{ value: chartData.y_label, angle: -90, position: "insideLeft", fill: "rgba(255,255,255,0.35)", fontSize: 10 }}
        />
        <Tooltip contentStyle={tooltipStyle} />
        <Legend wrapperStyle={{ fontSize: 11, color: "rgba(255,255,255,0.6)" }} />
        {chartData.datasets.map((ds, i) => (
          <Line
            key={i}
            type="monotone"
            dataKey={ds.label}
            stroke={CHART_COLORS[i % CHART_COLORS.length]}
            strokeWidth={2}
            dot={merged.length <= 15}
            activeDot={{ r: 4 }}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

// ── LaTeX sanitizer ───────────────────────────────────────────────────────────
// JSON's \f, \b, \t, \r escapes corrupt LaTeX commands sent by small LLMs.
// This restores them before KaTeX tries to render.
function sanitizeLatex(s: string): string {
  // 1. Restore control characters back to backslash + letter
  let out = s;
  out = out.replace(/\f/g, "\\f");       // form-feed (U+000C)  → \f  (fixes \frac, \forall)
  out = out.replace(/\x08/g, "\\b");     // backspace (U+0008)  → \b  (fixes \bar, \beta, \binom)
  out = out.replace(/\t/g, "\\t");       // tab       (U+0009)  → \t  (fixes \text, \theta, \times)
  out = out.replace(/\r/g, "\\r");       // CR        (U+000D)  → \r  (fixes \rho, \right)

  // 2. Fix orphaned fragments where the backslash was fully consumed:
  //    e.g. "ext{" should be "\text{", "rac{" should be "\frac{"
  out = out.replace(/(?<![a-zA-Z\\])rac\{/g, "\\frac{");
  out = out.replace(/(?<![a-zA-Z\\])ext\{/g, "\\text{");
  out = out.replace(/(?<![a-zA-Z\\])ar\{/g,  "\\bar{");
  out = out.replace(/(?<![a-zA-Z\\])ar\(/g,  "\\bar(");
  out = out.replace(/(?<![a-zA-Z\\])eta(?![a-zA-Z])/g, "\\beta");
  out = out.replace(/(?<![a-zA-Z\\])heta(?![a-zA-Z])/g, "\\theta");
  out = out.replace(/(?<![a-zA-Z\\])imes(?![a-zA-Z])/g, "\\times");
  out = out.replace(/(?<![a-zA-Z\\])ilde\{/g, "\\tilde{");
  out = out.replace(/(?<![a-zA-Z\\])ho(?![a-zA-Z])/g, "\\rho");
  out = out.replace(/(?<![a-zA-Z\\])ight[|)}\]]/g, (m) => "\\r" + m.slice(0));
  out = out.replace(/(?<![a-zA-Z\\])ig\|/g, "\\big|");
  out = out.replace(/(?<![a-zA-Z\\])ig\(/g, "\\big(");
  out = out.replace(/(?<![a-zA-Z\\])ig\)/g, "\\big)");
  out = out.replace(/(?<![a-zA-Z\\])Big\|/g, "\\Big|");
  out = out.replace(/(?<![a-zA-Z\\])egin\{/g, "\\begin{");
  out = out.replace(/(?<![a-zA-Z\\])inom\{/g, "\\binom{");
  out = out.replace(/(?<![a-zA-Z\\])um_/g, "\\sum_");
  out = out.replace(/(?<![a-zA-Z\\])um\b/g, "\\sum");
  out = out.replace(/(?<![a-zA-Z\\])orall/g, "\\forall");
  out = out.replace(/(?<![a-zA-Z\\])abla/g, "\\nabla");

  return out;
}

/** Convert informal `{ 1 if x > 0 0 otherwise }` into KaTeX cases (matches backend). */
function plainPiecewiseToCases(body: string): string | null {
  const inner = body.replace(/\s*&\s*/g, " ").trim();
  const m = inner.match(/^(.+?)\s+if\s+(.+)\s+(\S+)\s+otherwise\s*$/is);
  if (!m) return null;
  const [, v1, cond, v2] = m;
  return `\\begin{cases} ${v1.trim()} & \\text{if } ${cond.trim()} \\\\ ${v2.trim()} & \\text{otherwise} \\end{cases}`;
}

function normalizePiecewiseLatex(s: string): string {
  if (!s || !/if/i.test(s)) return s;

  let out = s.replace(
    /\\begin\{cases\}\s*([\s\S]*?)\s*\\end\{cases\}/g,
    (full, body: string) => {
      if (body.includes("\\\\")) return full;
      return plainPiecewiseToCases(body) ?? full;
    },
  );

  out = out.replace(
    /(\b[A-Za-z_]\w*\s*\([^)]*\)\s*=\s*)\{\s*([^}]+)\s*\}/g,
    (full, lhs: string, body: string) => {
      const fixed = plainPiecewiseToCases(body);
      return fixed ? `${lhs}${fixed}` : full;
    },
  );

  return out;
}

/** Balance $ delimiters and wrap bare LaTeX (matches backend math_normalize). */
function normalizeMathEntry(s: string): string {
  let t = sanitizeLatex(s.trim());
  if (!t) return t;
  if (/^\\text\{[^{}]*\}$/.test(t)) return "";
  t = t.replace(/^\\text\{([^{}]*)\}\s*/, "$1 ");
  t = normalizePiecewiseLatex(t);
  const dollars = (t.match(/\$/g) || []).length;
  if (dollars === 0 && /\\[a-zA-Z]|\\to\b|\\mathbb|[\^_{}]=/.test(t)) {
    return `$${t}$`;
  }
  if (dollars % 2 === 1) {
    if (t.endsWith("$") && !t.startsWith("$")) t = `$${t}`;
    else if (t.startsWith("$") && !t.endsWith("$")) t = `${t}$`;
  }
  return t;
}

function mathNeedsDisplayMode(latex: string): boolean {
  return /\\begin\{(cases|array|matrix|pmatrix|bmatrix|align)\}/.test(latex);
}

/** Standalone formula block (Key Formulas) — display layout for piecewise / tall math. */
function renderMathFormula(expr: string, key: string | number): React.ReactNode {
  const normalized = normalizeMathEntry(expr);
  if (!normalized.trim()) return null;

  let latex = normalized;
  if (latex.startsWith("$$") && latex.endsWith("$$")) latex = latex.slice(2, -2);
  else if (latex.startsWith("$") && latex.endsWith("$")) latex = latex.slice(1, -1);
  latex = sanitizeLatex(latex.trim());

  const displayMode = mathNeedsDisplayMode(latex);
  try {
    const html = katex.renderToString(latex, {
      throwOnError: false,
      displayMode,
    });
    return (
      <div
        key={key}
        className={`overflow-x-auto py-1 ${displayMode ? "flex justify-center" : "text-center"}`}
        dangerouslySetInnerHTML={{ __html: html }}
      />
    );
  } catch {
    return (
      <code key={key} className="text-violet-300 font-mono text-sm block text-center">
        {latex}
      </code>
    );
  }
}

// ── Math rendering helper ─────────────────────────────────────────────────────
// Splits text on $...$ or $$...$$ tokens, sanitizes LaTeX, renders with KaTeX.
// Returns true if a string looks like real math (has actual math LaTeX commands,
// not just \text{word} wrappers around plain English)
function isRealMath(s: string): boolean {
  // Strip all \text{...} wrappers — what remains must still have math
  const stripped = s.replace(/\\text\{[^}]*\}/g, "").trim();
  if (!stripped) return false;
  // Must contain a genuine math command or operator
  return /\\(?:frac|sum|prod|int|sqrt|bar|hat|vec|dot|lim|log|sin|cos|tan|exp|binom|partial|nabla|mathbb|infty|pm|mp|cdot|times|div|leq|geq|neq|approx|to|begin)|[=+^_]|\d.*[+\-*/=]/.test(stripped);
}

function renderMathText(text: string): React.ReactNode[] {
  // Strip \text{} wrappers that the LLM puts around plain English
  let processed = text;
  // If the entire text is \text{...}, just unwrap it
  if (/^\\text\{.*\}$/.test(processed.trim())) {
    processed = processed.trim().slice(6, -1);
  }
  // Replace remaining \text{word} fragments with just the word
  processed = processed.replace(/\\text\{([^}]+)\}/g, "$1");

  // If after cleanup there's no $ delimiter and no real LaTeX commands, render as plain text
  if (!processed.includes("$") && !/\\(?:frac|sum|prod|int|sqrt|bar|hat|binom|partial|nabla|theta|alpha|beta|gamma|rho|sigma|lambda|pi|phi|omega|mu|nu|tau|delta|epsilon|times|cdot|leq|geq|neq)/.test(processed)) {
    return [<span key={0}>{processed}</span>];
  }

  // Split on $...$ (single or double dollar) and render segments
  const parts = processed.split(/(\$\$[^$]+\$\$|\$[^$]+\$)/g);
  return parts.map((part, i) => {
    const isDisplay = part.startsWith("$$") && part.endsWith("$$") && part.length > 4;
    const isInline = !isDisplay && part.startsWith("$") && part.endsWith("$") && part.length > 2;

    if (isDisplay || isInline) {
      const raw = isDisplay ? part.slice(2, -2) : part.slice(1, -1);
      let latex = sanitizeLatex(raw);
      latex = normalizePiecewiseLatex(latex);
      const displayMode = isDisplay || mathNeedsDisplayMode(latex);
      try {
        const html = katex.renderToString(latex, {
          throwOnError: false,
          displayMode,
        });
        return (
          <span
            key={i}
            dangerouslySetInnerHTML={{ __html: html }}
            className={displayMode ? "block text-center my-1" : "inline-block align-middle"}
          />
        );
      } catch {
        return <code key={i} className="text-violet-300 font-mono text-sm">{latex}</code>;
      }
    }
    // Bare LaTeX without $ delimiters (e.g. "f: \\mathbb{R}^n \\to \\mathbb{R}")
    const cleaned = normalizePiecewiseLatex(sanitizeLatex(part));
    if (/\\[a-zA-Z]|\\to\b|\\mathbb|[\^_{}]/.test(cleaned)) {
      const displayMode = mathNeedsDisplayMode(cleaned);
      try {
        const html = katex.renderToString(cleaned, {
          throwOnError: false,
          displayMode,
        });
        return (
          <span
            key={i}
            dangerouslySetInnerHTML={{ __html: html }}
            className={displayMode ? "block text-center my-1" : "inline-block align-middle"}
          />
        );
      } catch {
        return <span key={i}>{cleaned}</span>;
      }
    }
    return <span key={i}>{part}</span>;
  });
}

const diffStyles: Record<Difficulty, string> = {
  easy: "bg-teal-500/20 text-teal-300 border border-teal-500/30",
  medium: "bg-indigo-500/20 text-indigo-300 border border-indigo-500/30",
  hard: "bg-violet-500/20 text-violet-300 border border-violet-500/30",
};

function DiffBadge({ difficulty }: { difficulty: Difficulty }) {
  return (
    <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${diffStyles[difficulty]}`}>
      {difficulty}
    </span>
  );
}

// ── Content badge helper ──────────────────────────────────────────────────────
function ContentBadges({ card }: { card: FlashcardOut }) {
  const hasMath =
    (card.figure_data?.math_content?.length ?? 0) > 0 || card.back.includes("$");
  const hasFigure = !!card.figure_data?.figure_description;
  const hasChart = !!card.figure_data?.chart_data?.chart_type;
  const hasImages = (card.figure_data?.figure_ids?.length ?? 0) > 0;

  return (
    <div className="flex items-center gap-1">
      {hasMath && (
        <span title="Math equations" className="h-5 w-5 rounded-md flex items-center justify-center bg-violet-500/20 border border-violet-500/30">
          <Sigma className="h-3 w-3 text-violet-400" />
        </span>
      )}
      {hasChart && (
        <span title="Interactive chart" className="h-5 w-5 rounded-md flex items-center justify-center bg-emerald-500/20 border border-emerald-500/30">
          <BarChart2 className="h-3 w-3 text-emerald-400" />
        </span>
      )}
      {hasImages && (
        <span title="Course figure" className="h-5 w-5 rounded-md flex items-center justify-center bg-sky-500/20 border border-sky-500/30">
          <Image className="h-3 w-3 text-sky-400" />
        </span>
      )}
      {hasFigure && !hasImages && !hasChart && (
        <span title="Visual description" className="h-5 w-5 rounded-md flex items-center justify-center bg-indigo-500/20 border border-indigo-500/30">
          <BarChart2 className="h-3 w-3 text-indigo-400" />
        </span>
      )}
    </div>
  );
}

// ── Card inner content (shared between FlipCard and FullscreenModal) ──────────
function CardBackContent({ card }: { card: FlashcardOut }) {
  const hasMath =
    (card.figure_data?.math_content?.length ?? 0) > 0 || card.back.includes("$");
  const hasFigure = !!card.figure_data?.figure_description;
  const hasChart = !!card.figure_data?.chart_data?.chart_type;
  const hasImages = (card.figure_data?.figure_ids?.length ?? 0) > 0;

  return (
    <>
      {/* Answer text with inline math rendering */}
      <p className="leading-relaxed">{renderMathText(card.back)}</p>

      {/* Extra standalone math expressions */}
      {(card.figure_data?.math_content?.filter(isRealMath)?.length ?? 0) > 0 && (
        <div
          className="w-full rounded-lg border border-violet-500/30 px-4 py-2 mt-1"
          style={{ background: "rgba(139,92,246,0.1)" }}
          onClick={(e) => e.stopPropagation()}
        >
          <div className="flex items-center gap-1.5 mb-1.5">
            <Sigma className="h-3.5 w-3.5 text-violet-500" />
            <span className="text-[11px] font-semibold text-violet-400 uppercase tracking-wide">
              Key Formulas
            </span>
          </div>
          <div className="flex flex-col gap-1.5">
            {card.figure_data!.math_content
              .filter((expr) => isRealMath(expr))
              .map((expr, i) => renderMathFormula(expr, i))}
          </div>
        </div>
      )}

      {/* Figure / chart description */}
      {hasFigure && !hasImages && (
        <div
          className="w-full rounded-lg border border-indigo-500/30 px-4 py-2 mt-1 text-left"
          style={{ background: "rgba(99,102,241,0.1)" }}
          onClick={(e) => e.stopPropagation()}
        >
          <div className="flex items-center gap-1.5 mb-1">
            <BarChart2 className="h-3.5 w-3.5 text-indigo-500" />
            <span className="text-[11px] font-semibold text-indigo-400 uppercase tracking-wide">
              Visual / Chart
            </span>
          </div>
          <p className="text-sm text-indigo-300 leading-snug">
            {card.figure_data!.figure_description}
          </p>
        </div>
      )}

      {/* Rendered chart */}
      {hasChart && (
        <div
          className="w-full rounded-xl border border-emerald-500/25 px-3 pt-3 pb-1 mt-1"
          style={{ background: "rgba(16,185,129,0.07)" }}
          onClick={(e) => e.stopPropagation()}
        >
          <div className="flex items-center gap-1.5 mb-2">
            <BarChart2 className="h-3.5 w-3.5 text-emerald-400" />
            <span className="text-[11px] font-semibold text-emerald-400 uppercase tracking-wide">
              Chart
            </span>
            {card.figure_data!.chart_data!.title && (
              <span className="text-[11px] text-emerald-300/70 ml-1">
                — {card.figure_data!.chart_data!.title}
              </span>
            )}
          </div>
          <ChartRenderer chartData={card.figure_data!.chart_data!} />
        </div>
      )}

      {/* Real course figures */}
      {hasImages && (
        <div
          className="w-full rounded-xl border border-sky-500/25 px-3 pt-3 pb-2 mt-1 text-left"
          style={{ background: "rgba(14,165,233,0.07)" }}
          onClick={(e) => e.stopPropagation()}
        >
          <div className="flex items-center gap-1.5 mb-2">
            <Image className="h-3.5 w-3.5 text-sky-400" />
            <span className="text-[11px] font-semibold text-sky-400 uppercase tracking-wide">
              Course Figure{(card.figure_data!.figure_ids!.length > 1) ? "s" : ""}
            </span>
          </div>
          <div className="flex flex-col gap-4">
            {card.figure_data!.figure_ids!.map((fid, i) => (
              <div key={fid} className="flex flex-col gap-1.5">
                <AuthImage
                  figureId={fid}
                  alt={`Course figure ${i + 1} — ${card.front}`}
                />
                {hasFigure && card.figure_data!.figure_description && (
                  <p className="text-[12px] text-sky-300/80 leading-snug italic px-1">
                    {i === 0 ? card.figure_data!.figure_description : `Figure ${i + 1}`}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </>
  );
}

// ── Fullscreen modal ─────────────────────────────────────────────────────────
function FullscreenModal({
  card,
  onClose,
}: {
  card: FlashcardOut;
  onClose: () => void;
}) {
  const [flipped, setFlipped] = useState(false);

  // Close on Escape
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      onClick={onClose}
    >
      {/* Backdrop */}
      <div className="absolute inset-0 bg-black/70 backdrop-blur-sm" />

      {/* Modal */}
      <div
        className="relative w-full max-w-3xl max-h-[90vh] flex flex-col z-10"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <ContentBadges card={card} />
            <DiffBadge difficulty={card.difficulty} />
          </div>
          <button
            onClick={onClose}
            className="h-8 w-8 rounded-lg border border-white/15 flex items-center justify-center text-white/50 hover:text-white hover:border-white/30 transition-colors"
            style={{ background: "rgba(255,255,255,0.06)" }}
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Card */}
        <div
          className="flex-1 overflow-y-auto rounded-2xl border border-white/10 backdrop-blur-xl"
          style={{ background: "rgba(15,15,35,0.95)" }}
        >
          {!flipped ? (
            <div
              className="min-h-[350px] p-8 flex flex-col items-center justify-center cursor-pointer"
              onClick={() => setFlipped(true)}
            >
              <span className="text-xs font-semibold text-white/40 uppercase tracking-widest mb-6">
                Question
              </span>
              <p className="text-2xl font-semibold leading-relaxed text-center text-white/90 max-w-xl">
                {card.front}
              </p>
              <div className="flex items-center justify-center gap-1.5 mt-8">
                <div className="h-1.5 w-1.5 rounded-full bg-indigo-400/50" />
                <p className="text-xs text-white/30">Tap to reveal answer</p>
                <div className="h-1.5 w-1.5 rounded-full bg-indigo-400/50" />
              </div>
            </div>
          ) : (
            <div
              className="min-h-[350px] p-8 flex flex-col items-center cursor-pointer"
              onClick={() => setFlipped(false)}
            >
              <span className="text-xs font-semibold text-white/40 uppercase tracking-widest mb-6">
                Answer
              </span>
              <div className="text-lg leading-relaxed text-center flex flex-col items-center gap-4 text-white/80 max-w-xl w-full">
                <CardBackContent card={card} />
              </div>
              <div className="flex items-center justify-center gap-1.5 mt-8">
                <div className="h-1.5 w-1.5 rounded-full bg-violet-400/60" />
                <p className="text-xs text-white/30">Tap to flip back</p>
                <div className="h-1.5 w-1.5 rounded-full bg-violet-400/60" />
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ── Flip card ─────────────────────────────────────────────────────────────────

function FlipCard({
  card,
  onExpand,
}: {
  card: FlashcardOut;
  onExpand: () => void;
}) {
  const [flipped, setFlipped] = useState(false);

  const hasImages = (card.figure_data?.figure_ids?.length ?? 0) > 0;

  return (
    <div
      className="relative w-full cursor-pointer select-none"
      style={{ perspective: "1200px", minHeight: hasImages ? 480 : 280 }}
      onClick={() => setFlipped((p) => !p)}
    >
      {/* Wrapper */}
      <div
        className="relative w-full h-full transition-transform duration-500 preserve-3d"
        style={{
          transform: flipped ? "rotateY(180deg)" : "rotateY(0deg)",
          minHeight: hasImages ? 480 : 280,
        }}
      >
        {/* Front */}
        <div
          className="absolute inset-0 backface-hidden rounded-2xl border border-white/10 p-7 flex flex-col justify-between backdrop-blur-xl"
          style={{ backfaceVisibility: "hidden", background: "rgba(255,255,255,0.06)" }}
        >
          <div className="flex justify-between items-start gap-2">
            <span className="text-xs font-semibold text-white/40 uppercase tracking-widest">
              Question
            </span>
            <div className="flex items-center gap-1.5">
              <ContentBadges card={card} />
              <DiffBadge difficulty={card.difficulty} />
              <button
                title="Open fullscreen"
                onClick={(e) => { e.stopPropagation(); onExpand(); }}
                className="h-6 w-6 rounded-md flex items-center justify-center border border-white/10 text-white/30 hover:text-white/70 hover:border-white/25 transition-colors ml-1"
                style={{ background: "rgba(255,255,255,0.04)" }}
              >
                <Expand className="h-3 w-3" />
              </button>
            </div>
          </div>
          <p className="text-xl font-semibold leading-snug text-center flex-1 flex items-center justify-center mt-4 px-2 text-white/90">
            {card.front}
          </p>
          <div className="flex items-center justify-center gap-1.5 mt-4">
            <div className="h-1.5 w-1.5 rounded-full bg-indigo-400/50" />
            <p className="text-xs text-white/30">Tap to reveal answer</p>
            <div className="h-1.5 w-1.5 rounded-full bg-indigo-400/50" />
          </div>
        </div>

        {/* Back */}
        <div
          className="absolute inset-0 backface-hidden rounded-2xl border border-indigo-500/20 p-7 flex flex-col justify-between overflow-y-auto backdrop-blur-xl"
          style={{ backfaceVisibility: "hidden", transform: "rotateY(180deg)", minHeight: hasImages ? 480 : 280, background: "rgba(99,102,241,0.1)" }}
        >
          <div className="flex justify-between items-start gap-2">
            <span className="text-xs font-semibold text-white/40 uppercase tracking-widest">
              Answer
            </span>
            <div className="flex items-center gap-1.5">
              <ContentBadges card={card} />
              <DiffBadge difficulty={card.difficulty} />
              <button
                title="Open fullscreen"
                onClick={(e) => { e.stopPropagation(); onExpand(); }}
                className="h-6 w-6 rounded-md flex items-center justify-center border border-white/10 text-white/30 hover:text-white/70 hover:border-white/25 transition-colors ml-1"
                style={{ background: "rgba(255,255,255,0.04)" }}
              >
                <Expand className="h-3 w-3" />
              </button>
            </div>
          </div>

          <div className="text-base leading-relaxed text-center flex-1 flex flex-col items-center justify-center mt-4 px-2 gap-3 text-white/80">
            <CardBackContent card={card} />
          </div>

          <div className="flex items-center justify-center gap-1.5 mt-4">
            <div className="h-1.5 w-1.5 rounded-full bg-violet-400/60" />
            <p className="text-xs text-white/30">Tap to flip back</p>
            <div className="h-1.5 w-1.5 rounded-full bg-violet-400/60" />
          </div>
        </div>
      </div>
    </div>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

const DIFFICULTY_FILTERS: Array<{ label: string; value: string }> = [
  { label: "All", value: "" },
  { label: "Easy", value: "easy" },
  { label: "Medium", value: "medium" },
  { label: "Hard", value: "hard" },
];

export default function FlashcardsPage() {
  const router = useRouter();

  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [selectedDocId, setSelectedDocId] = useState("");
  const [data, setData] = useState<FlashcardListResponse | null>(null);
  const [diffFilter, setDiffFilter] = useState("");
  const [currentIdx, setCurrentIdx] = useState(0);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [genProgress, setGenProgress] = useState(0);
  const [genStep, setGenStep] = useState("");
  const [genResult, setGenResult] = useState<GenerationResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [fullscreenCard, setFullscreenCard] = useState<FlashcardOut | null>(null);

  const cards = data?.flashcards ?? [];

  useEffect(() => {
    if (!Cookies.get("access_token")) router.push("/login");
  }, [router]);

  useEffect(() => {
    documentsApi
      .list()
      .then((res) => {
        const ready = (res.data as DocumentOut[]).filter((d) => d.status === "ready");
        setDocuments(ready);
        if (ready.length > 0) setSelectedDocId(ready[0].id);
      })
      .catch(() => setError("Failed to load documents."))
      .finally(() => setLoadingDocs(false));
  }, []);

  const loadCards = useCallback(
    async (docId: string, diff?: string) => {
      if (!docId) return;
      setLoading(true);
      setError(null);
      try {
        const params: { difficulty?: string; language?: string } = {
          ...(getTranslationParams() ?? {}),
        };
        if (diff) params.difficulty = diff;
        const res = await studyApi.flashcards(docId, Object.keys(params).length ? params : undefined);
        const payload = res.data as FlashcardListResponse;
        setData(payload);
        const list = payload.flashcards ?? [];
        try {
          const progRes = await studyApi.flashcardProgress(docId, diff ? { difficulty: diff } : undefined);
          const p = progRes.data;
          const saved = typeof p.current_index === "number" ? p.current_index : 0;
          const idx = list.length ? Math.min(Math.max(0, saved), list.length - 1) : 0;
          setCurrentIdx(idx);
        } catch {
          setCurrentIdx(0);
        }
      } catch {
        setData(null);
        setCurrentIdx(0);
      } finally {
        setLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    if (selectedDocId) {
      setGenResult(null);
      loadCards(selectedDocId, diffFilter);
    }
  }, [selectedDocId, diffFilter, loadCards]);

  useEffect(() => {
    if (!selectedDocId || cards.length === 0) return;
    const difficultyKey = diffFilter || "";
    const handle = setTimeout(() => {
      studyApi
        .upsertFlashcardProgress(selectedDocId, {
          difficulty_key: difficultyKey,
          current_index: currentIdx,
          deck_total: cards.length,
        })
        .catch(() => {});
    }, 600);
    return () => clearTimeout(handle);
  }, [currentIdx, selectedDocId, diffFilter, cards.length]);

  async function resetDeckProgress() {
    if (!selectedDocId || cards.length === 0) return;
    setCurrentIdx(0);
    try {
      await studyApi.upsertFlashcardProgress(selectedDocId, {
        difficulty_key: diffFilter || "",
        current_index: 0,
        deck_total: cards.length,
      });
    } catch {
      /* ignore */
    }
  }

  async function handleGenerate() {
    if (!selectedDocId) return;
    setGenerating(true);
    setError(null);
    setGenProgress(0);

    const isRegen = cards.length > 0;

    if (isRegen) {
      // ── Flashcards-only re-generation (fast path) ──────────────────────────
      setGenStep("Linking figures to concepts…");
      const REGEN_STAGES: Array<{ label: string; target: number; delay: number }> = [
        { label: "Linking figures to concepts…", target: 20,  delay: 600  },
        { label: "Generating flashcards (LLM)…", target: 80,  delay: 8000 },
        { label: "Saving to database…",           target: 95,  delay: 600  },
      ];
      const intervals: ReturnType<typeof setInterval>[] = [];
      let stageIdx = 0;
      const advance = () => {
        if (stageIdx >= REGEN_STAGES.length) {
          setGenStep("Finalising…");
          const creep = setInterval(() => {
            setGenProgress((prev) => { if (prev >= 99) { clearInterval(creep); return prev; } return prev + 0.1; });
          }, 300);
          intervals.push(creep);
          return;
        }
        const { label, target, delay } = REGEN_STAGES[stageIdx];
        setGenStep(label);
        const TICK = 120;
        const steps = Math.max(1, Math.floor(delay / TICK));
        let tick = 0;
        const interval = setInterval(() => {
          tick++;
          setGenProgress((prev) => Math.min(prev + (target - prev) * (tick / steps), target));
          if (tick >= steps) { clearInterval(interval); stageIdx++; advance(); }
        }, TICK);
        intervals.push(interval);
      };
      advance();
      try {
        const res = await studyApi.generateFlashcardsOnly(selectedDocId);
        intervals.forEach(clearInterval);
        setGenProgress(100);
        setGenStep("Done!");
        setGenResult(res.data as GenerationResponse);
        await loadCards(selectedDocId, diffFilter);
      } catch (err: unknown) {
        intervals.forEach(clearInterval);
        setError(
          (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
            "Re-generation failed."
        );
      } finally {
        setGenerating(false);
        setGenProgress(0);
        setGenStep("");
      }
      return;
    }

    // ── Full first-time generation ─────────────────────────────────────────
    setGenStep("Extracting concepts…");

    // Simulate progress through realistic stages while API call runs
    const STAGES: Array<{ label: string; target: number; delay: number }> = [
      { label: "Extracting concepts…",          target: 12,  delay: 400  },
      { label: "Building context from chunks…", target: 28,  delay: 1200 },
      { label: "Linking figures to concepts…",  target: 42,  delay: 1800 },
      { label: "Generating flashcards (LLM)…",  target: 65,  delay: 3000 },
      { label: "Generating exam questions…",     target: 80,  delay: 2000 },
      { label: "Generating summaries…",          target: 90,  delay: 1500 },
      { label: "Saving to database…",            target: 97,  delay: 1000 },
    ];

    // Collect all interval IDs so we can clear them all when the API responds
    const intervals: ReturnType<typeof setInterval>[] = [];

    let stageIdx = 0;
    const advance = () => {
      if (stageIdx >= STAGES.length) {
        // All stages done but API still running — slowly creep 97 → 99
        setGenStep("Finalising — please wait…");
        const creep = setInterval(() => {
          setGenProgress((prev) => {
            if (prev >= 99) { clearInterval(creep); return prev; }
            return prev + 0.06;
          });
        }, 400);
        intervals.push(creep);
        return;
      }
      const { label, target, delay } = STAGES[stageIdx];
      setGenStep(label);
      const TICK = 120;
      const steps = Math.max(1, Math.floor(delay / TICK));
      let tick = 0;
      const interval = setInterval(() => {
        tick++;
        setGenProgress((prev) => {
          const next = prev + (target - prev) * (tick / steps);
          return Math.min(next, target);
        });
        if (tick >= steps) {
          clearInterval(interval);
          stageIdx++;
          advance();
        }
      }, TICK);
      intervals.push(interval);
    };
    advance();

    try {
      const res = await studyApi.generate(selectedDocId);
      intervals.forEach(clearInterval);
      setGenProgress(100);
      setGenStep("Done!");
      setGenResult(res.data as GenerationResponse);
      await loadCards(selectedDocId, diffFilter);
    } catch (err: unknown) {
      intervals.forEach(clearInterval);
      setError(
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
          "Generation failed."
      );
    } finally {
      setGenerating(false);
      setGenProgress(0);
      setGenStep("");
    }
  }

  const selectedDoc = documents.find((d) => d.id === selectedDocId);

  return (
    <>
    <main className={cn(learningMainClass, "space-y-6")}>
      <LearningPageHeader
        title="Flashcards"
        description="Spaced recall practice generated from your course PDFs."
        actions={
          selectedDoc ? (
            <button
              onClick={handleGenerate}
              disabled={generating}
              className={cn(studyPrimaryButtonClass(generating))}
            >
              {generating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              {cards.length > 0 ? "Re-generate" : "Generate"}
            </button>
          ) : undefined
        }
        toolbar={
          !loadingDocs && documents.length > 0 ? (
            <>
              <BookOpen className="h-4 w-4 text-slate-500 shrink-0" />
              <select
                className="learning-select flex-1 min-w-0 max-w-full"
                value={selectedDocId}
                onChange={(e) => setSelectedDocId(e.target.value)}
                aria-label="Course document"
              >
                {documents.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.original_filename}
                  </option>
                ))}
              </select>
            </>
          ) : undefined
        }
      />


        {cards.length > 0 && (
          <div className="flex gap-2 flex-wrap">
            {DIFFICULTY_FILTERS.map((f) => (
              <button key={f.value} onClick={() => setDiffFilter(f.value)}
                className={`px-3 py-1 rounded-full text-sm font-medium transition-colors border ${
                  diffFilter === f.value
                    ? "bg-indigo-500/20 text-indigo-300 border-indigo-500/40"
                    : "border-white/10 text-white/40 hover:border-indigo-500/30 hover:text-white/70"
                }`}>{f.label}</button>
            ))}
          </div>
        )}

        {genResult && <div className="rounded-xl border border-teal-500/30 px-4 py-3 text-sm text-teal-300" style={{ background: "rgba(20,184,166,0.08)" }}>{genResult.message}</div>}
        {error && <div className="rounded-xl border border-white/20 px-4 py-3 text-sm text-white/60" style={{ background: "rgba(255,255,255,0.06)" }}>{error}</div>}

        {/* Generation progress bar */}
        {generating && (
          <div className="rounded-2xl border border-indigo-500/25 px-5 py-4 space-y-3" style={{ background: "rgba(99,102,241,0.09)" }}>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Loader2 className="h-4 w-4 text-indigo-400 animate-spin" />
                <span className="text-sm font-medium text-indigo-300">{genStep}</span>
              </div>
              <span className="text-xs font-semibold tabular-nums text-indigo-400">{Math.round(genProgress)}%</span>
            </div>
            <div className="h-2 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.07)" }}>
              <div
                className="h-full rounded-full transition-all duration-150"
                style={{
                  width: `${genProgress}%`,
                  background: "linear-gradient(90deg, #6366f1, #8b5cf6, #a78bfa)",
                  boxShadow: "0 0 10px rgba(139,92,246,0.5)",
                }}
              />
            </div>
            <p className="text-[11px] text-white/30">
              This may take a minute — the AI is reading all your course content.
            </p>
          </div>
        )}

        {(loadingDocs || loading) && <div className="flex items-center gap-2 text-white/40"><Loader2 className="h-4 w-4 animate-spin" /> Loading…</div>}

        {!loadingDocs && documents.length === 0 && (
          <div className="rounded-2xl border border-white/10 py-12 text-center backdrop-blur-xl" style={{ background: "rgba(255,255,255,0.04)" }}>
            <BookOpen className="h-8 w-8 mx-auto text-white/20 mb-3" />
            <p className="font-medium text-white/60">No ready documents found</p>
            <button onClick={() => router.push("/upload")} className="mt-4 px-4 py-2 rounded-xl text-sm font-semibold text-white" style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}>Upload a document</button>
          </div>
        )}

        {!loading && data?.total === 0 && selectedDoc && (
          <div className="rounded-2xl border border-white/10 py-12 text-center backdrop-blur-xl" style={{ background: "rgba(255,255,255,0.04)" }}>
            <Layers className="h-8 w-8 mx-auto text-white/20 mb-3" />
            <p className="font-medium text-white/60">No flashcards yet</p>
            <p className="text-sm text-white/30 mt-1">{data.total === 0 && diffFilter ? "No cards match this filter." : "Click Generate to create flashcards from your concepts."}</p>
          </div>
        )}

        {!loading && cards.length > 0 && (
          <div className="space-y-4">
            <div className="rounded-xl border border-indigo-500/25 px-4 py-3 text-xs text-white/50 space-y-2" style={{ background: "rgba(99,102,241,0.08)" }}>
              <p>
                Progress is saved automatically. Use <span className="text-white/70 font-medium">Start over</span> to reset this deck to the first card on this device account.
              </p>
            </div>
            <div className="flex items-center justify-between text-sm text-white/40">
              <span>{currentIdx + 1} / {cards.length}</span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={resetDeckProgress}
                  className="flex items-center gap-1 text-amber-300/90 hover:text-amber-200 transition-colors"
                >
                  <RotateCcw className="h-3.5 w-3.5" /> Start over
                </button>
              </div>
            </div>
            <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
              <div className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all" style={{ width: `${((currentIdx + 1) / cards.length) * 100}%` }} />
            </div>
            <FlipCard key={cards[currentIdx].id} card={cards[currentIdx]} onExpand={() => setFullscreenCard(cards[currentIdx])} />
            <div className="flex justify-between">
              <button onClick={() => setCurrentIdx((p) => Math.max(0, p - 1))} disabled={currentIdx === 0} className="flex items-center gap-1.5 px-4 py-2 rounded-xl border border-white/10 text-sm text-white/60 hover:text-white/90 hover:border-white/20 transition-all disabled:opacity-30" style={{ background: "rgba(255,255,255,0.04)" }}>
                <ChevronLeft className="h-4 w-4" /> Previous
              </button>
              <button onClick={() => setCurrentIdx((p) => Math.min(cards.length - 1, p + 1))} disabled={currentIdx === cards.length - 1} className="flex items-center gap-1.5 px-4 py-2 rounded-xl border border-white/10 text-sm text-white/60 hover:text-white/90 hover:border-white/20 transition-all disabled:opacity-30" style={{ background: "rgba(255,255,255,0.04)" }}>
                Next <ChevronRight className="h-4 w-4" />
              </button>
            </div>
            <details className="mt-4">
              <summary className="text-sm text-white/30 cursor-pointer hover:text-white/60 transition-colors">View all {cards.length} cards</summary>
              <div className="grid grid-cols-1 gap-3 mt-3">
                {cards.map((c, i) => (
                  <button key={c.id} className={`text-left rounded-xl border p-3 transition-all ${
                    i === currentIdx ? "border-indigo-500/50 bg-indigo-500/10" : "border-white/10 hover:border-indigo-500/30"
                  }`} style={{ background: i === currentIdx ? undefined : "rgba(255,255,255,0.03)" }} onClick={() => setCurrentIdx(i)}>
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-xs text-white/30">#{i + 1}</span>
                      <DiffBadge difficulty={c.difficulty} />
                    </div>
                    <p className="text-sm font-medium text-white/70 line-clamp-2">{c.front}</p>
                  </button>
                ))}
              </div>
            </details>
          </div>
        )}
      </main>

      {/* Fullscreen card modal */}
      {fullscreenCard && (
        <FullscreenModal card={fullscreenCard} onClose={() => setFullscreenCard(null)} />
      )}
    </>
  );
}
