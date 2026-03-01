"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Cookies from "js-cookie";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  BrainCircuit,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Clock,
  Eye,
  History,
  Loader2,
  PlusCircle,
  RotateCcw,
  Trash2,
  Trophy,
  XCircle,
} from "lucide-react";
import { AnimatedBackground } from "@/components/animated-background";
import { documentsApi, examsApi } from "@/lib/api";
import {
  AnswerItem,
  AttemptHistoryItem,
  AttemptResult,
  Difficulty,
  DocumentOut,
  ExamCreate,
  ExamDetail,
  ExamOut,
  ExamQuestionOut,
  ExamQuestionReview,
} from "@/types";

// ── Types ─────────────────────────────────────────────────────────────────────

type View = "list" | "create" | "taking" | "result" | "history";

// ── Helpers ────────────────────────────────────────────────────────────────────

const diffBadge: Record<Difficulty, string> = {
  easy: "bg-teal-500/20 text-teal-300 border border-teal-500/30",
  medium: "bg-indigo-500/20 text-indigo-300 border border-indigo-500/30",
  hard: "bg-violet-500/20 text-violet-300 border border-violet-500/30",
};

function Slider({
  label,
  value,
  onChange,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
}) {
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-sm text-slate-300">
        <span>{label}</span>
        <span>{Math.round(value * 100)}%</span>
      </div>
      <input
        type="range"
        min={0}
        max={100}
        value={Math.round(value * 100)}
        onChange={(e) => onChange(Number(e.target.value) / 100)}
        className="w-full accent-indigo-500"
      />
    </div>
  );
}

function formatTime(seconds: number) {
  const m = Math.floor(seconds / 60)
    .toString()
    .padStart(2, "0");
  const s = (seconds % 60).toString().padStart(2, "0");
  return `${m}:${s}`;
}

// ══════════════════════════════════════════════════════════════════════════════
// Exam List View
// ══════════════════════════════════════════════════════════════════════════════

function ExamListView({
  exams,
  loading,
  onCreateNew,
  onStartExam,
  onDeleteExam,
  onHistory,
}: {
  exams: ExamOut[];
  loading: boolean;
  onCreateNew: () => void;
  onStartExam: (examId: string) => void;
  onDeleteExam: (examId: string) => void;
  onHistory: () => void;
}) {
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Exams</h1>
          <p className="text-slate-400 text-sm mt-1">
            AI-generated exams from your documents
          </p>
        </div>
        <div className="flex gap-2">
          <button onClick={onHistory} className="flex items-center gap-1.5 px-4 py-2 rounded-xl text-sm font-semibold text-white/70 border border-white/10 hover:border-indigo-500/30 hover:text-white transition-all" style={{ background: "rgba(255,255,255,0.04)" }}>
            <History className="w-4 h-4" />
            History
          </button>
          <button onClick={onCreateNew} className="flex items-center gap-1.5 px-4 py-2 rounded-xl text-sm font-semibold text-white transition-all hover:-translate-y-0.5 hover:shadow-lg hover:shadow-indigo-500/20" style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}>
            <PlusCircle className="w-4 h-4" />
            New Exam
          </button>
        </div>
      </div>

      {loading ? (
        <div className="flex justify-center py-20">
          <Loader2 className="w-8 h-8 animate-spin text-indigo-400" />
        </div>
      ) : exams.length === 0 ? (
        <div className="rounded-2xl border border-white/10 py-12 text-center backdrop-blur-xl" style={{ background: "rgba(255,255,255,0.04)" }}>
          <ClipboardList className="w-8 h-8 mx-auto text-white/20 mb-3" />
          <p className="font-medium text-white/60">No exams yet.</p>
          <p className="text-white/30 text-sm mt-1">Generate study materials first, then create an exam.</p>
          <button onClick={onCreateNew} className="mt-4 flex items-center gap-1.5 px-4 py-2 rounded-xl text-sm font-semibold text-white mx-auto" style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}>
            <PlusCircle className="w-4 h-4" />
            Create First Exam
          </button>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {exams.map((exam) => (
            <div key={exam.id} className="rounded-2xl border border-white/10 hover:border-indigo-500/30 backdrop-blur-xl transition-all p-4 flex flex-col gap-3" style={{ background: "rgba(255,255,255,0.04)" }}>
              <div>
                <p className="text-white font-semibold text-base truncate">{exam.title}</p>
                {exam.description && <p className="text-white/40 text-xs mt-0.5 line-clamp-2">{exam.description}</p>}
              </div>
              <div className="flex items-center gap-4 text-sm text-white/40">
                <span className="flex items-center gap-1"><ClipboardList className="w-3.5 h-3.5" />{exam.total_questions} questions</span>
                {exam.time_limit_minutes && <span className="flex items-center gap-1"><Clock className="w-3.5 h-3.5" />{exam.time_limit_minutes} min</span>}
              </div>
              <p className="text-xs text-white/25">{new Date(exam.created_at).toLocaleDateString()}</p>
              <div className="flex gap-2">
                <button onClick={() => onStartExam(exam.id)} className="flex-1 flex items-center justify-center gap-1.5 py-2 rounded-xl text-sm font-semibold text-white" style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}>Take Exam</button>
                <button onClick={() => onDeleteExam(exam.id)} className="px-3 py-2 rounded-xl border border-white/10 text-violet-400 hover:border-violet-500/40 hover:bg-violet-500/10 transition-all" style={{ background: "rgba(255,255,255,0.04)" }}><Trash2 className="w-4 h-4" /></button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ══════════════════════════════════════════════════════════════════════════════
// Create Exam View
// ══════════════════════════════════════════════════════════════════════════════

function CreateExamView({
  onBack,
  onCreate,
}: {
  onBack: () => void;
  onCreate: (payload: ExamCreate) => void;
}) {
  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [docLoading, setDocLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [createProgress, setCreateProgress] = useState(0);
  const [createStep, setCreateStep] = useState("");
  const [error, setError] = useState<string | null>(null);

  const [selectedDoc, setSelectedDoc] = useState<string>("");
  const [title, setTitle] = useState("My Exam");
  const [description, setDescription] = useState("");
  const [totalQ, setTotalQ] = useState(10);
  const [timeLimit, setTimeLimit] = useState<number | "">("");
  const [easy, setEasy] = useState(0.33);
  const [medium, setMedium] = useState(0.34);
  const [hard, setHard] = useState(0.33);

  useEffect(() => {
    documentsApi
      .list()
      .then((r) => {
        const all = Array.isArray(r.data) ? (r.data as DocumentOut[]) : [];
        const ready = all.filter((d) => d.status === "ready");
        setDocuments(ready);
        if (ready.length > 0) setSelectedDoc(ready[0].id);
      })
      .catch(() => setError("Failed to load documents."))
      .finally(() => setDocLoading(false));
  }, []);

  const fractionSum = easy + medium + hard;
  const fractionOk = fractionSum <= 1.01;

  async function handleCreate() {
    if (!selectedDoc) return setError("Please select a document.");
    if (!title.trim()) return setError("Please enter a title.");
    if (!fractionOk) return setError("Difficulty fractions must not exceed 100%.");
    setCreating(true);
    setError(null);
    setCreateProgress(0);

    const STAGES: Array<{ label: string; target: number; delay: number }> = [
      { label: "Loading question bank\u2026",         target: 20,  delay: 600  },
      { label: "Selecting questions by difficulty\u2026", target: 50,  delay: 1200 },
      { label: "Building exam\u2026",                   target: 85,  delay: 1500 },
      { label: "Saving to database\u2026",              target: 97,  delay: 600  },
    ];
    const intervals: ReturnType<typeof setInterval>[] = [];
    let stageIdx = 0;
    const advance = () => {
      if (stageIdx >= STAGES.length) {
        setCreateStep("Finalising\u2026");
        const creep = setInterval(() => {
          setCreateProgress((p) => { if (p >= 99) { clearInterval(creep); return p; } return p + 0.1; });
        }, 300);
        intervals.push(creep);
        return;
      }
      const { label, target, delay } = STAGES[stageIdx];
      setCreateStep(label);
      const TICK = 120;
      const steps = Math.max(1, Math.floor(delay / TICK));
      let tick = 0;
      const interval = setInterval(() => {
        tick++;
        setCreateProgress((prev) => Math.min(prev + (target - prev) * (tick / steps), target));
        if (tick >= steps) { clearInterval(interval); stageIdx++; advance(); }
      }, TICK);
      intervals.push(interval);
    };
    advance();

    try {
      await onCreate({
        document_id: selectedDoc,
        title: title.trim(),
        description: description.trim() || undefined,
        total_questions: totalQ,
        time_limit_minutes: timeLimit === "" ? undefined : Number(timeLimit),
        easy_fraction: easy,
        medium_fraction: medium,
        hard_fraction: hard,
      });
      intervals.forEach(clearInterval);
      setCreateProgress(100);
      setCreateStep("Done!");
    } catch (e: unknown) {
      intervals.forEach(clearInterval);
      const msg =
        (e as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Failed to generate exam.";
      setError(msg);
    } finally {
      setCreating(false);
      setCreateProgress(0);
      setCreateStep("");
    }
  }

  return (
    <div className="max-w-xl mx-auto space-y-6">
      <button
        onClick={onBack}
        className="flex items-center gap-2 text-slate-400 hover:text-white text-sm transition-colors"
      >
        <ArrowLeft className="w-4 h-4" />
        Back to Exams
      </button>

      <h1 className="text-2xl font-bold text-white">Create New Exam</h1>

      {error && (
        <div className="flex items-center gap-2 text-red-400 bg-red-900/20 border border-red-800 rounded-lg px-4 py-3 text-sm">
          <AlertCircle className="w-4 h-4 shrink-0" />
          {error}
        </div>
      )}

      <div className="rounded-2xl border border-white/10 backdrop-blur-xl p-6 space-y-5" style={{ background: "rgba(255,255,255,0.04)" }}>
        {/* Document */}
        <div className="space-y-1.5">
          <label className="text-sm font-medium text-white/60">Document</label>
          {docLoading ? (
            <p className="text-white/30 text-sm">Loading documents…</p>
          ) : documents.length === 0 ? (
            <p className="text-white/30 text-sm">No ready documents found. Upload and process a PDF first.</p>
          ) : (
            <select value={selectedDoc} onChange={(e) => setSelectedDoc(e.target.value)} className="w-full text-sm px-3 py-2 rounded-xl border border-white/10 text-white/70 outline-none focus:border-indigo-500/50" style={{ background: "rgba(255,255,255,0.06)" }}>
              {documents.map((d) => <option key={d.id} value={d.id} style={{ background: "#0a0a18" }}>{d.original_filename}</option>)}
            </select>
          )}
        </div>

        {/* Title */}
        <div className="space-y-1.5">
          <label className="text-sm font-medium text-white/60">Exam Title</label>
          <input value={title} onChange={(e) => setTitle(e.target.value)} className="w-full text-sm px-3 py-2 rounded-xl border border-white/10 text-white placeholder-white/25 outline-none focus:border-indigo-500/50" style={{ background: "rgba(255,255,255,0.06)" }} />
        </div>

        {/* Description */}
        <div className="space-y-1.5">
          <label className="text-sm font-medium text-white/60">Description (optional)</label>
          <input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Brief description…" className="w-full text-sm px-3 py-2 rounded-xl border border-white/10 text-white placeholder-white/25 outline-none focus:border-indigo-500/50" style={{ background: "rgba(255,255,255,0.06)" }} />
        </div>

        {/* Total questions + time limit */}
        <div className="grid grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <label className="text-sm font-medium text-white/60">Questions</label>
            <input type="number" min={1} max={100} value={totalQ} onChange={(e) => setTotalQ(Math.max(1, Number(e.target.value)))} className="w-full text-sm px-3 py-2 rounded-xl border border-white/10 text-white outline-none focus:border-indigo-500/50" style={{ background: "rgba(255,255,255,0.06)" }} />
          </div>
          <div className="space-y-1.5">
            <label className="text-sm font-medium text-white/60">Time limit (min)</label>
            <input type="number" min={1} value={timeLimit} onChange={(e) => setTimeLimit(e.target.value === "" ? "" : Math.max(1, Number(e.target.value)))} placeholder="No limit" className="w-full text-sm px-3 py-2 rounded-xl border border-white/10 text-white placeholder-white/25 outline-none focus:border-indigo-500/50" style={{ background: "rgba(255,255,255,0.06)" }} />
          </div>
        </div>

        {/* Difficulty distribution */}
        <div className="space-y-3 pt-1">
          <p className="text-sm text-white/60 font-medium">Difficulty Distribution</p>
          <Slider label="Easy" value={easy} onChange={setEasy} />
          <Slider label="Medium" value={medium} onChange={setMedium} />
          <Slider label="Hard" value={hard} onChange={setHard} />
          {!fractionOk && <p className="text-violet-300 text-xs">Total exceeds 100% ({Math.round(fractionSum * 100)}%). Adjust sliders.</p>}
        </div>

        <button onClick={handleCreate} disabled={creating || docLoading || documents.length === 0} className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl text-sm font-semibold text-white transition-all hover:-translate-y-0.5 hover:shadow-lg hover:shadow-indigo-500/20 disabled:opacity-50" style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}>
          {creating ? <><Loader2 className="w-4 h-4 animate-spin" />Generating Exam…</> : <><PlusCircle className="w-4 h-4" />Generate Exam</>}
        </button>

        {creating && (
          <div className="rounded-2xl border border-indigo-500/30 p-5 space-y-3 backdrop-blur-xl mt-4" style={{ background: "rgba(99,102,241,0.08)" }}>
            <div className="flex items-center justify-between text-sm">
              <span className="flex items-center gap-2 font-medium text-white/70"><Loader2 className="h-4 w-4 animate-spin text-indigo-400" />{createStep}</span>
              <span className="text-white/30">{Math.round(createProgress)}%</span>
            </div>
            <div className="h-2 w-full rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
              <div className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all duration-300" style={{ width: `${createProgress}%` }} />
            </div>
            <p className="text-xs text-white/30">Assembling your exam from the question bank…</p>
          </div>
        )}
      </div>
    </div>
  );
}

// ══════════════════════════════════════════════════════════════════════════════
// Exam Taking View
// ══════════════════════════════════════════════════════════════════════════════

function TakingView({
  exam,
  onSubmit,
  onBack,
}: {
  exam: ExamDetail;
  onSubmit: (answers: AnswerItem[]) => void;
  onBack: () => void;
}) {
  const [current, setCurrent] = useState(0);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);

  // Timer
  const [elapsed, setElapsed] = useState(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const timeLimitSec = exam.time_limit_minutes ? exam.time_limit_minutes * 60 : null;

  useEffect(() => {
    timerRef.current = setInterval(() => setElapsed((p) => p + 1), 1000);
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, []);

  useEffect(() => {
    if (timeLimitSec && elapsed >= timeLimitSec) {
      handleSubmit();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [elapsed, timeLimitSec]);

  function handleSubmit() {
    if (timerRef.current) clearInterval(timerRef.current);
    setSubmitting(true);
    const items: AnswerItem[] = Object.entries(answers).map(([qid, ans]) => ({
      question_id: qid,
      answer: ans,
    }));
    onSubmit(items);
  }

  const q = exam.questions[current];
  const answered = Object.keys(answers).length;
  const total = exam.questions.length;
  const progress = Math.round((answered / total) * 100);

  return (
    <div className="max-w-2xl mx-auto space-y-5">
      {/* Header bar */}
      <div className="flex items-center justify-between">
        <button onClick={onBack} className="flex items-center gap-2 text-white/40 hover:text-white text-sm transition-colors">
          <ArrowLeft className="w-4 h-4" /> Exit
        </button>
        <h2 className="text-white font-semibold truncate max-w-xs">{exam.title}</h2>
        <div className="flex items-center gap-3 text-white/40 text-sm">
          {timeLimitSec && (
            <span className={`flex items-center gap-1 font-mono ${timeLimitSec - elapsed < 60 ? "text-violet-300" : ""}`}>
              <Clock className="w-3.5 h-3.5" />{formatTime(timeLimitSec - elapsed)}
            </span>
          )}
          <span>{answered}/{total}</span>
        </div>
      </div>

      {/* Progress bar */}
      <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
        <div className="h-full bg-gradient-to-r from-indigo-500 to-violet-500 rounded-full transition-all duration-300" style={{ width: `${progress}%` }} />
      </div>

      {/* Question card */}
      <div className="rounded-2xl border border-white/10 backdrop-blur-xl p-5 space-y-4" style={{ background: "rgba(255,255,255,0.04)" }}>
        <div>
          <div className="flex items-center justify-between mb-2">
            <span className="text-white/30 text-xs">Question {current + 1} of {total}</span>
            <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${diffBadge[q.difficulty as Difficulty] ?? "bg-white/10 text-white/40"}`}>{q.difficulty}</span>
          </div>
          <p className="text-white/85 text-base leading-relaxed">{q.stem}</p>
        </div>
        <div className="space-y-2">
          {q.question_type === "mcq" && q.options ? (
            Object.entries(q.options).map(([key, text]) => {
              const selected = answers[q.question_id] === key;
              return (
                <button
                  key={key}
                  onClick={() =>
                    setAnswers((prev) => ({ ...prev, [q.question_id]: key }))
                  }
                  className={`w-full text-left rounded-lg border px-4 py-3 text-sm transition-colors ${
                    selected
                  ? "border-indigo-500/60 bg-indigo-500/15 text-white"
                    : "border-white/10 text-white/50 hover:border-indigo-500/30 hover:text-white/80"
                  }`}
                >
                  <span className="font-medium mr-2">{key}.</span>
                  {text}
                </button>
              );
            })
          ) : (
            <textarea
              value={answers[q.question_id] ?? ""}
              onChange={(e) =>
                setAnswers((prev) => ({ ...prev, [q.question_id]: e.target.value }))
              }
              rows={4}
              placeholder="Write your answer here…"
              className="w-full rounded-xl border border-white/10 text-white px-3 py-2 text-sm resize-none outline-none focus:border-indigo-500/50" style={{ background: "rgba(255,255,255,0.06)" } as React.CSSProperties}
            />
          )}
        </div>
      </div>

      {/* Navigation */}
      <div className="flex items-center justify-between gap-3">
        <button onClick={() => setCurrent((p) => Math.max(0, p - 1))} disabled={current === 0} className="flex items-center gap-1 px-4 py-2 rounded-xl border border-white/10 text-sm text-white/60 hover:text-white/90 hover:border-white/20 transition-all disabled:opacity-30" style={{ background: "rgba(255,255,255,0.04)" }}>
          <ChevronLeft className="w-4 h-4" /> Previous
        </button>

        {current < total - 1 ? (
          <button onClick={() => setCurrent((p) => p + 1)} className="flex items-center gap-1 px-4 py-2 rounded-xl text-sm font-semibold text-white" style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}>
            Next <ChevronRight className="w-4 h-4" />
          </button>
        ) : (
          <button onClick={handleSubmit} disabled={submitting} className="flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold text-white disabled:opacity-50" style={{ background: "linear-gradient(135deg, #14b8a6, #6366f1)" }}>
            {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4" />}
            Submit Exam
          </button>
        )}
      </div>

      {/* Question navigator dots */}
      <div className="flex flex-wrap gap-2 pt-2">
        {exam.questions.map((_, i) => {
          const qId = exam.questions[i].question_id;
          const isAnswered = qId in answers;
          return (
            <button
              key={i}
              onClick={() => setCurrent(i)}
              className={`w-8 h-8 rounded-full text-xs font-medium transition-colors ${
                i === current
                  ? "bg-indigo-500 text-white"
                  : isAnswered
                    ? "bg-teal-500/20 text-teal-300"
                    : "border border-white/10 text-white/30 hover:border-indigo-500/30 hover:text-white/60"
              }`}
            >
              {i + 1}
            </button>
          );
        })}
      </div>
    </div>
  );
}

// ══════════════════════════════════════════════════════════════════════════════
// Result View
// ══════════════════════════════════════════════════════════════════════════════

function ResultView({
  result,
  onRetake,
  onBack,
}: {
  result: AttemptResult;
  onRetake: () => void;
  onBack: () => void;
}) {
  const [showReview, setShowReview] = useState(false);
  const pct = result.percentage ?? 0;
  const scoreColor =
    pct >= 80 ? "text-green-400" : pct >= 50 ? "text-yellow-400" : "text-red-400";

  // Per-concept data (exclude the "__none__" bucket from display if empty)
  const conceptEntries = Object.entries(result.per_concept_scores ?? {}).filter(
    ([key, cs]) => key !== "__none__" || cs.total > 0,
  );
  const noneEntry = (result.per_concept_scores ?? {})["__none__"];

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <button
        onClick={onBack}
        className="flex items-center gap-2 text-slate-400 hover:text-white text-sm transition-colors"
      >
        <ArrowLeft className="w-4 h-4" />
        Back to Exams
      </button>

      {/* Score card */}
      <div className="rounded-2xl border border-white/10 backdrop-blur-xl py-8 flex flex-col items-center gap-4" style={{ background: "rgba(255,255,255,0.04)" }}>
        <Trophy className="w-12 h-12 text-yellow-400" />
        <h2 className="text-2xl font-bold text-white">Exam Complete</h2>
        <p className={`text-5xl font-extrabold ${scoreColor}`}>{pct}%</p>
        <p className="text-white/40 text-sm">{result.score} / {result.total} correct</p>
        <div className="flex gap-3 mt-2">
          <button onClick={onRetake} className="flex items-center gap-2 px-4 py-2 rounded-xl border border-white/10 text-sm text-white/60 hover:text-white hover:border-white/20 transition-all" style={{ background: "rgba(255,255,255,0.04)" }}>
            <RotateCcw className="w-4 h-4" /> Retake
          </button>
          <button onClick={() => setShowReview((p) => !p)} className="flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold text-white" style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}>
            <BookOpen className="w-4 h-4" />{showReview ? "Hide" : "Review"} Answers
          </button>
        </div>
      </div>

      {/* Per-concept score breakdown */}
      {conceptEntries.length > 0 && (
        <div className="rounded-2xl border border-white/10 backdrop-blur-xl p-5 space-y-4" style={{ background: "rgba(255,255,255,0.04)" }}>
          <h3 className="text-white font-semibold text-base flex items-center gap-2">
            <BrainCircuit className="w-5 h-5 text-indigo-400" />
            Performance by Concept
          </h3>
          <div className="space-y-3">
            {conceptEntries.map(([conceptId, cs]) => {
              const cpct = cs.percentage ?? 0;
              const barColor =
                cpct >= 80 ? "from-teal-500 to-green-500"
                : cpct >= 50 ? "from-indigo-500 to-violet-500"
                : "from-violet-600 to-red-500";
              const label = conceptId === "__none__" ? "Uncategorised" : conceptId.slice(0, 8) + "…";
              return (
                <div key={conceptId} className="space-y-1">
                  <div className="flex justify-between text-xs text-white/50">
                    <span className="font-mono">{label}</span>
                    <span>{cs.score}/{cs.total} &nbsp;·&nbsp; <span className={cpct >= 80 ? "text-teal-300" : cpct >= 50 ? "text-indigo-300" : "text-violet-300"}>{cpct}%</span></span>
                  </div>
                  <div className="h-2 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
                    <div
                      className={`h-full rounded-full bg-gradient-to-r ${barColor} transition-all duration-500`}
                      style={{ width: `${cpct}%` }}
                    />
                  </div>
                </div>
              );
            })}
            {noneEntry && conceptEntries.some(([k]) => k !== "__none__") && (
              <p className="text-white/20 text-xs mt-1">
                {noneEntry.total} question{noneEntry.total !== 1 ? "s" : ""} had no concept assigned
                ({noneEntry.score} correct).
              </p>
            )}
          </div>
        </div>
      )}

      {/* Per-question review */}
      {showReview && (
        <div className="space-y-4">
          <h3 className="text-white font-semibold text-lg">Answer Review</h3>
          {result.questions.map((q, i) => {
            const userAns = result.answers[q.question_id] ?? "";
            const gradingResult = result.per_question_results?.[q.question_id];
            const correct =
              q.question_type === "mcq"
                ? userAns.toUpperCase() === q.answer.toUpperCase()
                : gradingResult != null
                  ? gradingResult.correct
                  : null; // not yet graded

            return (
              <div key={q.id} className={`rounded-2xl backdrop-blur-xl border p-4 space-y-3 ${
                  correct === true ? "border-teal-500/40" : correct === false ? "border-violet-500/40" : "border-white/10"
                }`} style={{ background: "rgba(255,255,255,0.04)" }}>
                <div className="flex items-start gap-2">
                  {correct === true && <CheckCircle2 className="w-5 h-5 text-teal-400 shrink-0 mt-0.5" />}
                  {correct === false && <XCircle className="w-5 h-5 text-violet-400 shrink-0 mt-0.5" />}
                  {correct === null && <AlertCircle className="w-5 h-5 text-yellow-400 shrink-0 mt-0.5" />}
                  <div className="flex-1">
                    <span className="text-white/30 text-xs mb-1 block">Q{i + 1} — <span className={`font-medium ${diffBadge[q.difficulty as Difficulty] ?? ""} px-1.5 py-0.5 rounded-full`}>{q.difficulty}</span></span>
                    <p className="text-white/85 text-sm leading-snug">{q.stem}</p>
                  </div>
                </div>
                <div className="space-y-2 text-sm">
                  {q.question_type === "mcq" && q.options && (
                    <div className="space-y-1">
                      {Object.entries(q.options).map(([key, text]) => {
                        const isCorrectOpt =
                          key.toUpperCase() === q.answer.toUpperCase();
                        const isUserOpt =
                          key.toUpperCase() === userAns.toUpperCase();
                        return (
                          <div
                            key={key}
                            className={`flex items-center gap-2 rounded px-3 py-1.5 ${
                              isCorrectOpt
                                ? "bg-teal-500/10 text-teal-300 border border-teal-500/30"
                                : isUserOpt && !isCorrectOpt
                                  ? "bg-violet-500/10 text-violet-300 border border-violet-500/30"
                                  : "text-white/40"
                            }`}
                          >
                            <span className="font-medium w-4">{key}.</span>
                            <span>{text}</span>
                            {isCorrectOpt && (
                              <CheckCircle2 className="w-3.5 h-3.5 ml-auto text-green-400" />
                            )}
                            {isUserOpt && !isCorrectOpt && (
                              <XCircle className="w-3.5 h-3.5 ml-auto text-red-400" />
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {q.question_type === "short_answer" && (
                    <div className="space-y-1">
                      <p className="text-white/30 text-xs">Your answer:</p>
                      <p className="text-white/80 rounded-xl px-3 py-2 border border-white/10" style={{ background: "rgba(255,255,255,0.04)" }}>
                        {userAns || <span className="italic text-white/25">No answer</span>}
                      </p>
                      <p className="text-white/30 text-xs">Model answer:</p>
                      <p className="text-teal-300 rounded-xl px-3 py-2 border border-teal-500/20" style={{ background: "rgba(20,184,166,0.08)" }}>{q.answer}</p>
                      {gradingResult && (
                        <div className="flex items-center gap-3 pt-1 text-xs text-white/30">
                          <span>
                            Method:&nbsp;
                            <span className="text-white/50 font-medium capitalize">
                              {gradingResult.grading_method.replace("_", " ")}
                            </span>
                          </span>
                          {gradingResult.similarity != null && (
                            <span>
                              Similarity:&nbsp;
                              <span className={
                                gradingResult.similarity >= 0.82 ? "text-teal-300" :
                                gradingResult.similarity >= 0.60 ? "text-yellow-300" :
                                "text-violet-300"
                              }>
                                {(gradingResult.similarity * 100).toFixed(1)}%
                              </span>
                            </span>
                          )}
                        </div>
                      )}
                    </div>
                  )}

                  {q.explanation && (
                    <p className="text-white/30 text-xs border-t border-white/8 pt-2 mt-2">
                      <span className="text-white/50 font-medium">Explanation: </span>{q.explanation}
                    </p>
                  )}
                  {q.citations.length > 0 && (
                    <p className="text-white/25 text-xs">Sources: {q.citations.join(" · ")}</p>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ══════════════════════════════════════════════════════════════════════════════
// History View — all past exam results
// ══════════════════════════════════════════════════════════════════════════════

function HistoryView({
  history,
  loading,
  onViewResult,
  onBack,
}: {
  history: AttemptHistoryItem[];
  loading: boolean;
  onViewResult: (examId: string, attemptId: string) => void;
  onBack: () => void;
}) {
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <button
            onClick={onBack}
            className="flex items-center gap-2 text-slate-400 hover:text-white text-sm transition-colors mb-2"
          >
            <ArrowLeft className="w-4 h-4" />
            Back to Exams
          </button>
          <h1 className="text-2xl font-bold text-white">Exam History</h1>
          <p className="text-slate-400 text-sm mt-1">
            All your past exam results
          </p>
        </div>
      </div>

      {loading ? (
        <div className="flex justify-center py-20">
          <Loader2 className="w-8 h-8 animate-spin text-indigo-400" />
        </div>
      ) : history.length === 0 ? (
        <div
          className="rounded-2xl border border-white/10 py-12 text-center backdrop-blur-xl"
          style={{ background: "rgba(255,255,255,0.04)" }}
        >
          <History className="w-8 h-8 mx-auto text-white/20 mb-3" />
          <p className="font-medium text-white/60">No exam results yet.</p>
          <p className="text-white/30 text-sm mt-1">
            Take an exam to see your results here.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {history.map((item) => {
            const pct = item.percentage ?? 0;
            const scoreColor =
              pct >= 80
                ? "text-green-400"
                : pct >= 50
                  ? "text-yellow-400"
                  : "text-red-400";
            const scoreBg =
              pct >= 80
                ? "bg-green-500/10 border-green-500/30"
                : pct >= 50
                  ? "bg-yellow-500/10 border-yellow-500/30"
                  : "bg-red-500/10 border-red-500/30";

            return (
              <div
                key={item.id}
                className="rounded-2xl border border-white/10 hover:border-indigo-500/30 backdrop-blur-xl transition-all p-4 flex items-center gap-4"
                style={{ background: "rgba(255,255,255,0.04)" }}
              >
                {/* Score badge */}
                <div
                  className={`flex-shrink-0 w-16 h-16 rounded-xl border flex flex-col items-center justify-center ${scoreBg}`}
                >
                  <span className={`text-lg font-bold ${scoreColor}`}>
                    {pct}%
                  </span>
                  <span className="text-[10px] text-white/30">
                    {item.score}/{item.total}
                  </span>
                </div>

                {/* Info */}
                <div className="flex-1 min-w-0">
                  <p className="text-white font-semibold text-sm truncate">
                    {item.exam_title}
                  </p>
                  {item.exam_description && (
                    <p className="text-white/30 text-xs mt-0.5 truncate">
                      {item.exam_description}
                    </p>
                  )}
                  <div className="flex items-center gap-3 mt-1.5 text-xs text-white/30">
                    <span className="flex items-center gap-1">
                      <Clock className="w-3 h-3" />
                      {item.submitted_at
                        ? new Date(item.submitted_at).toLocaleDateString(
                            undefined,
                            {
                              year: "numeric",
                              month: "short",
                              day: "numeric",
                              hour: "2-digit",
                              minute: "2-digit",
                            },
                          )
                        : "—"}
                    </span>
                    <span className="flex items-center gap-1">
                      <ClipboardList className="w-3 h-3" />
                      {item.total} questions
                    </span>
                  </div>
                </div>

                {/* View button */}
                <button
                  onClick={() => onViewResult(item.exam_id, item.id)}
                  className="flex items-center gap-1.5 px-3 py-2 rounded-xl text-sm font-semibold text-white transition-all hover:-translate-y-0.5 hover:shadow-lg hover:shadow-indigo-500/20"
                  style={{
                    background: "linear-gradient(135deg, #6366f1, #8b5cf6)",
                  }}
                >
                  <Eye className="w-4 h-4" />
                  View
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ══════════════════════════════════════════════════════════════════════════════
// Main Page
// ══════════════════════════════════════════════════════════════════════════════

export default function ExamsPage() {
  const router = useRouter();
  const [view, setView] = useState<View>("list");
  const [exams, setExams] = useState<ExamOut[]>([]);
  const [listLoading, setListLoading] = useState(true);
  const [activeExam, setActiveExam] = useState<ExamDetail | null>(null);
  const [attemptId, setAttemptId] = useState<string | null>(null);
  const [result, setResult] = useState<AttemptResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<AttemptHistoryItem[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);

  // Auth guard
  useEffect(() => {
    if (!Cookies.get("access_token")) router.push("/login");
  }, [router]);

  // Load exam list
  const loadExams = useCallback(async () => {
    setListLoading(true);
    try {
      const { data } = await examsApi.list();
      setExams(data.exams);
    } catch {
      setError("Failed to load exams.");
    } finally {
      setListLoading(false);
    }
  }, []);

  useEffect(() => {
    loadExams();
  }, [loadExams]);

  // Create exam
  async function handleCreate(payload: ExamCreate) {
    const { data } = await examsApi.generate(payload);
    setExams((prev) => [data.exam, ...prev]);
    setActiveExam(data.exam);
    setView("list");
  }

  // Start exam → create attempt
  async function handleStartExam(examId: string) {
    setError(null);
    try {
      const examRes = await examsApi.get(examId);
      setActiveExam(examRes.data);

      const attemptRes = await examsApi.startAttempt(examId);
      setAttemptId(attemptRes.data.id);
      setView("taking");
    } catch {
      setError("Failed to start exam. Please try again.");
    }
  }

  // Submit answers
  async function handleSubmit(answers: AnswerItem[]) {
    if (!activeExam || !attemptId) return;
    try {
      const { data } = await examsApi.submitAttempt(
        activeExam.id,
        attemptId,
        answers,
      );
      setResult(data);
      setView("result");
    } catch {
      setError("Failed to submit exam. Please try again.");
    }
  }

  // Delete exam
  async function handleDeleteExam(examId: string) {
    try {
      await examsApi.delete(examId);
      setExams((prev) => prev.filter((e) => e.id !== examId));
    } catch {
      setError("Failed to delete exam.");
    }
  }

  // Retake
  async function handleRetake() {
    if (!activeExam) return;
    await handleStartExam(activeExam.id);
  }

  // Load exam history
  async function loadHistory() {
    setHistoryLoading(true);
    try {
      const { data } = await examsApi.history();
      setHistory(data.attempts);
    } catch {
      setError("Failed to load exam history.");
    } finally {
      setHistoryLoading(false);
    }
  }

  // Open history view
  async function handleOpenHistory() {
    setView("history");
    await loadHistory();
  }

  // View a past result
  async function handleViewResult(examId: string, attemptId: string) {
    setError(null);
    try {
      const { data } = await examsApi.getAttempt(examId, attemptId);
      setResult(data);
      setView("result");
    } catch {
      setError("Failed to load exam result.");
    }
  }

  return (
    <div className="min-h-screen relative" style={{ background: "#0a0a18" }}>
      <AnimatedBackground />
      <div className="pointer-events-none fixed inset-0 z-[1] overflow-hidden">
        <div className="absolute top-[-20%] right-[-10%] h-[600px] w-[600px] rounded-full bg-indigo-600/15 blur-[140px]" />
        <div className="absolute bottom-[-15%] left-[-8%] h-[500px] w-[500px] rounded-full bg-violet-600/15 blur-[140px]" />
      </div>
      <div className="pointer-events-none fixed inset-0 z-[1]" style={{ backgroundImage: "radial-gradient(rgba(255,255,255,0.04) 1px, transparent 1px)", backgroundSize: "40px 40px" }} />

      <header className="sticky top-0 z-30 border-b border-white/8 backdrop-blur-2xl" style={{ background: "rgba(10,10,24,0.7)" }}>
        <div className="max-w-4xl mx-auto px-4 h-16 flex items-center gap-3">
          <button onClick={() => router.push("/dashboard")} className="flex items-center gap-1.5 text-sm text-white/50 hover:text-white/90 transition-colors">
            <ArrowLeft className="h-4 w-4" /> Dashboard
          </button>
          <span className="text-white/20">|</span>
          <div className="flex items-center gap-2">
            <div className="h-7 w-7 rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center"><BrainCircuit className="h-4 w-4 text-white" /></div>
            <span className="font-bold text-base text-white flex items-center gap-2"><ClipboardList className="h-4 w-4 text-indigo-400" /> Exams</span>
          </div>
        </div>
      </header>

      <div className="relative z-10 max-w-4xl mx-auto px-4 py-8">
        {error && (
          <div className="mb-4 flex items-center gap-2 text-violet-300 border border-violet-500/30 rounded-xl px-4 py-3 text-sm" style={{ background: "rgba(139,92,246,0.08)" }}>
            <AlertCircle className="w-4 h-4 shrink-0" />
            {error}
            <button onClick={() => setError(null)} className="ml-auto text-white/40 hover:text-white">×</button>
          </div>
        )}

        {view === "list" && (
          <ExamListView
            exams={exams}
            loading={listLoading}
            onCreateNew={() => setView("create")}
            onStartExam={handleStartExam}
            onDeleteExam={handleDeleteExam}
            onHistory={handleOpenHistory}
          />
        )}

        {view === "create" && (
          <CreateExamView
            onBack={() => setView("list")}
            onCreate={handleCreate}
          />
        )}

        {view === "taking" && activeExam && (
          <TakingView
            exam={activeExam}
            onSubmit={handleSubmit}
            onBack={() => setView("list")}
          />
        )}

        {view === "result" && result && (
          <ResultView
            result={result}
            onRetake={handleRetake}
            onBack={() => {
              setResult(null);
              setAttemptId(null);
              setActiveExam(null);
              setView("list");
            }}
          />
        )}

        {view === "history" && (
          <HistoryView
            history={history}
            loading={historyLoading}
            onViewResult={handleViewResult}
            onBack={() => setView("list")}
          />
        )}
      </div>
    </div>
  );
}
