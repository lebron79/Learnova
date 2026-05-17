"use client";

import {
  CourseDocumentSelect,
  LearningPageHeader,
  learningMainClass,
  resolveInitialCourseId,
} from "@/components/learning-shell";
import { studyPrimaryButtonClass } from "@/components/study-shell";
import { cn } from "@/lib/utils";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Cookies from "js-cookie";
import {
  ArrowLeft,
  BookOpen,
  BrainCircuit,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ClipboardList,
  Loader2,
  Sparkles,
  XCircle,
} from "lucide-react";
import { documentsApi, studyApi } from "@/lib/api";
import { getTranslationParams } from "@/lib/language";
import {
  Difficulty,
  DocumentOut,
  GenerationResponse,
  QuestionListResponse,
  QuestionOut,
  QuestionType,
} from "@/types";

// ── Helpers ────────────────────────────────────────────────────────────────────

const diffStyles: Record<Difficulty, string> = {
  easy: "bg-teal-500/20 text-teal-300 border border-teal-500/30",
  medium: "bg-indigo-500/20 text-indigo-300 border border-indigo-500/30",
  hard: "bg-violet-500/20 text-violet-300 border border-violet-500/30",
};

const typeStyles: Record<QuestionType, string> = {
  mcq: "bg-indigo-500/20 text-indigo-300 border border-indigo-500/30",
  short_answer: "bg-violet-500/20 text-violet-300 border border-violet-500/30",
};

function QuestionCard({ question }: { question: QuestionOut }) {
  const [selected, setSelected] = useState<string | null>(null);
  const [revealed, setRevealed] = useState(false);
  const [open, setOpen] = useState(false);
  const isMCQ = question.question_type === "mcq" && question.options;

  function handleOption(key: string) {
    if (revealed) return;
    setSelected(key);
    setRevealed(true);
  }

  const isCorrect = selected === question.answer;

  return (
    <div className="rounded-2xl border border-white/10 backdrop-blur-xl" style={{ background: "rgba(255,255,255,0.04)" }}>
      <button className="w-full text-left px-5 py-4" onClick={() => !isMCQ && setOpen((p) => !p)}>
        <div className="flex items-start justify-between gap-3">
          <p className="text-sm font-semibold leading-snug flex-1 text-white/80">{question.stem}</p>
          <div className="flex items-center gap-1.5 shrink-0">
            <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${typeStyles[question.question_type]}`}>{question.question_type === "mcq" ? "MCQ" : "Short"}</span>
            <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${diffStyles[question.difficulty]}`}>{question.difficulty}</span>
            {!isMCQ && (open ? <ChevronUp className="h-4 w-4 text-white/30" /> : <ChevronDown className="h-4 w-4 text-white/30" />)}
          </div>
        </div>
      </button>

      <div className="px-5 pb-5 pt-0 space-y-3 border-t border-white/8">
        {/* MCQ options */}
        {isMCQ && question.options && (
          <div className="space-y-2">
            {(["A", "B", "C", "D"] as const).map((key) => {
              if (!question.options![key]) return null;
              const isAnswer = key === question.answer;
              const isSelected = key === selected;
              let cls =
                "w-full text-left text-sm px-4 py-2.5 rounded-xl border transition-colors text-white/70 ";
              if (!revealed) {
                cls += "border-white/10 hover:border-indigo-500/40 hover:bg-indigo-500/10";
              } else if (isAnswer) {
                cls += "border-teal-500/50 bg-teal-500/10 text-teal-300 font-medium";
              } else if (isSelected) {
                cls += "border-violet-500/40 bg-violet-500/10 text-violet-300";
              } else {
                cls += "border-white/10 opacity-40";
              }
              return (
                <button key={key} className={cls} onClick={() => handleOption(key)} disabled={revealed}>
                  <span className="font-semibold mr-2">{key}.</span>
                  {question.options![key]}
                </button>
              );
            })}

            {revealed && (
              <div
                className={`flex items-center gap-2 text-sm px-3 py-2 rounded-xl mt-2 ${
                  isCorrect
                    ? "bg-teal-500/10 text-teal-300 border border-teal-500/30"
                    : "bg-violet-500/10 text-violet-300 border border-violet-500/30"
                }`}
              >
                {isCorrect ? (
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                ) : (
                  <XCircle className="h-4 w-4 shrink-0" />
                )}
                {isCorrect ? "Correct!" : `Incorrect. Correct answer: ${question.answer}`}
              </div>
            )}

            {/* Explanation (shown after answer revealed) */}
            {revealed && question.explanation && (
              <div className="rounded-xl px-3 py-2 text-sm text-white/50 border border-white/10" style={{ background: "rgba(255,255,255,0.04)" }}>
                <span className="font-semibold text-white/70">Explanation: </span>
                {question.explanation}
              </div>
            )}
          </div>
        )}

        {/* Short answer (toggle reveal) */}
        {!isMCQ && open && (
          <div className="space-y-2">
            <div className="bg-muted/40 rounded-lg px-3 py-2">
              <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1">
                Answer
              </p>
              <p className="text-sm">{question.answer}</p>
            </div>
            {question.explanation && (
              <div className="bg-muted/40 rounded-lg px-3 py-2 text-sm text-muted-foreground">
                <span className="font-semibold text-foreground">Explanation: </span>
                {question.explanation}
              </div>
            )}
          </div>
        )}

        {(isMCQ ? revealed : open) && question.citations.length > 0 && (
          <details className="text-xs">
            <summary className="text-white/30 cursor-pointer hover:text-white/60">
              {question.citations.length} citation{question.citations.length !== 1 ? "s" : ""}
            </summary>
            <ul className="mt-1.5 space-y-1 pl-3 border-l-2 border-white/10">
              {question.citations.map((c, i) => (
                <li key={i} className="text-white/30 italic">"{c}"</li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </div>
  );
}

// ── Filter bar ─────────────────────────────────────────────────────────────────

function FilterBtn({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button onClick={onClick}
      className={`px-3 py-1 rounded-full text-sm font-medium transition-colors border ${
        active ? "bg-indigo-500/20 text-indigo-300 border-indigo-500/40" : "border-white/10 text-white/40 hover:border-indigo-500/30 hover:text-white/70"
      }`}>{children}</button>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function QuestionsPage() {
  const router = useRouter();

  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [selectedDocId, setSelectedDocId] = useState("");
  const [data, setData] = useState<QuestionListResponse | null>(null);
  const [diffFilter, setDiffFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [genProgress, setGenProgress] = useState(0);
  const [genStep, setGenStep] = useState("");
  const [genResult, setGenResult] = useState<GenerationResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!Cookies.get("access_token")) router.push("/login");
  }, [router]);

  useEffect(() => {
    documentsApi
      .list()
      .then((res) => {
        const ready = (res.data as DocumentOut[]).filter((d) => d.status === "ready");
        setDocuments(ready);
        setSelectedDocId(resolveInitialCourseId(ready));
      })
      .catch(() => setError("Failed to load documents."))
      .finally(() => setLoadingDocs(false));
  }, []);

  const loadQuestions = useCallback(
    async (docId: string, diff?: string, type?: string) => {
      if (!docId) return;
      setLoading(true);
      setError(null);
      try {
        const params: { difficulty?: string; question_type?: string; language?: string } = {
          ...(getTranslationParams() ?? {}),
        };
        if (diff) params.difficulty = diff;
        if (type) params.question_type = type;
        const res = await studyApi.questions(docId, Object.keys(params).length ? params : undefined);
        setData(res.data as QuestionListResponse);
      } catch {
        setData(null);
      } finally {
        setLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    if (selectedDocId) {
      setGenResult(null);
      loadQuestions(selectedDocId, diffFilter, typeFilter);
    } else {
      setData(null);
    }
  }, [selectedDocId, diffFilter, typeFilter, loadQuestions]);

  async function handleGenerate() {
    if (!selectedDocId) return;
    setGenerating(true);
    setError(null);
    setGenProgress(0);

    const STAGES: Array<{ label: string; target: number; delay: number }> = [
      { label: "Extracting concepts…",          target: 12,  delay: 400  },
      { label: "Building context from chunks…", target: 28,  delay: 1200 },
      { label: "Generating summaries…",          target: 50,  delay: 3000 },
      { label: "Generating flashcards…",         target: 65,  delay: 3000 },
      { label: "Generating questions (LLM)…",    target: 90,  delay: 4000 },
      { label: "Saving to database…",            target: 97,  delay: 1000 },
    ];
    const intervals: ReturnType<typeof setInterval>[] = [];
    let stageIdx = 0;
    const advance = () => {
      if (stageIdx >= STAGES.length) {
        setGenStep("Finalising — please wait…");
        const creep = setInterval(() => {
          setGenProgress((p) => { if (p >= 99) { clearInterval(creep); return p; } return p + 0.06; });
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
        setGenProgress((prev) => Math.min(prev + (target - prev) * (tick / steps), target));
        if (tick >= steps) { clearInterval(interval); stageIdx++; advance(); }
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
      await loadQuestions(selectedDocId, diffFilter, typeFilter);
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

  const questions = data?.questions ?? [];
  const selectedDoc = documents.find((d) => d.id === selectedDocId);

  return (
    <main className={cn(learningMainClass, "space-y-6")}>
        <LearningPageHeader
          title="Question Bank"
          description="Practice MCQ and short-answer items generated from one course at a time."
          toolbar={
            !loadingDocs && documents.length > 0 ? (
              <CourseDocumentSelect
                documents={documents}
                value={selectedDocId}
                onChange={setSelectedDocId}
              />
            ) : undefined
          }
          actions={
            selectedDoc ? (
              <button
                onClick={handleGenerate}
                disabled={generating}
                className={cn(studyPrimaryButtonClass(generating), "inline-flex items-center gap-1.5")}
              >
                {generating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                {questions.length > 0 ? "Re-generate" : "Generate"}
              </button>
            ) : undefined
          }
        />

        {!loadingDocs && documents.length > 0 && !selectedDocId && (
          <div className="rounded-2xl border border-study-border py-10 text-center bg-study-surface/80">
            <BookOpen className="h-8 w-8 mx-auto text-study-cream-muted/40 mb-3" />
            <p className="font-medium text-study-cream">Select a course</p>
            <p className="text-sm text-study-cream-muted mt-1">Choose a PDF above to view or generate questions.</p>
          </div>
        )}

        {selectedDocId && questions.length > 0 && (
          <div className="flex flex-wrap gap-2">
            <FilterBtn active={diffFilter === ""} onClick={() => setDiffFilter("")}>All</FilterBtn>
            <FilterBtn active={diffFilter === "easy"} onClick={() => setDiffFilter("easy")}>Easy</FilterBtn>
            <FilterBtn active={diffFilter === "medium"} onClick={() => setDiffFilter("medium")}>Medium</FilterBtn>
            <FilterBtn active={diffFilter === "hard"} onClick={() => setDiffFilter("hard")}>Hard</FilterBtn>
            <span className="w-px bg-white/10 mx-1" />
            <FilterBtn active={typeFilter === ""} onClick={() => setTypeFilter("")}>All types</FilterBtn>
            <FilterBtn active={typeFilter === "mcq"} onClick={() => setTypeFilter("mcq")}>MCQ</FilterBtn>
            <FilterBtn active={typeFilter === "short_answer"} onClick={() => setTypeFilter("short_answer")}>Short</FilterBtn>
          </div>
        )}

        {generating && (
          <div className="rounded-2xl border border-indigo-500/30 p-5 space-y-3 backdrop-blur-xl" style={{ background: "rgba(99,102,241,0.08)" }}>
            <div className="flex items-center justify-between text-sm">
              <span className="flex items-center gap-2 font-medium text-white/70"><Loader2 className="h-4 w-4 animate-spin text-indigo-400" />{genStep}</span>
              <span className="text-white/30">{Math.round(genProgress)}%</span>
            </div>
            <div className="h-2 w-full rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
              <div className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all duration-300" style={{ width: `${genProgress}%` }} />
            </div>
            <p className="text-xs text-white/30">Generating study materials via LLM — this may take 1–3 minutes.</p>
          </div>
        )}

        {genResult && <div className="rounded-xl border border-teal-500/30 px-4 py-3 text-sm text-teal-300" style={{ background: "rgba(20,184,166,0.08)" }}>{genResult.message}</div>}
        {error && <div className="rounded-xl border border-white/20 px-4 py-3 text-sm text-white/60" style={{ background: "rgba(255,255,255,0.06)" }}>{error}</div>}
        {selectedDocId && (loadingDocs || loading) && (
          <div className="flex items-center gap-2 text-white/40">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading…
          </div>
        )}

        {!loadingDocs && documents.length === 0 && (
          <div className="rounded-2xl border border-white/10 py-12 text-center backdrop-blur-xl" style={{ background: "rgba(255,255,255,0.04)" }}>
            <BookOpen className="h-8 w-8 mx-auto text-white/20 mb-3" />
            <p className="font-medium text-white/60">No ready documents found</p>
            <button onClick={() => router.push("/upload")} className="mt-4 px-4 py-2 rounded-xl text-sm font-semibold text-white" style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}>Upload a document</button>
          </div>
        )}

        {!loading && data?.total === 0 && selectedDoc && (
          <div className="rounded-2xl border border-white/10 py-12 text-center backdrop-blur-xl" style={{ background: "rgba(255,255,255,0.04)" }}>
            <ClipboardList className="h-8 w-8 mx-auto text-white/20 mb-3" />
            <p className="font-medium text-white/60">No questions yet</p>
            <p className="text-sm text-white/30 mt-1">{diffFilter || typeFilter ? "No questions match the current filters." : "Click Generate to create questions from your concepts."}</p>
          </div>
        )}

        {!loading && questions.length > 0 && (
          <div className="space-y-3">
            <p className="text-sm text-white/30">{questions.length} question{questions.length !== 1 ? "s" : ""}</p>
            {questions.map((q) => <QuestionCard key={q.id} question={q} />)}
          </div>
        )}
      </main>
  );
}
