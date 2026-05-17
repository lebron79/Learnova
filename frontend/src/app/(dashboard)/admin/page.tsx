"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import axios from "axios";
import {
  ArrowLeft,
  BarChart3,
  CheckCircle2,
  ClipboardList,
  Loader2,
  Save,
  SlidersHorizontal,
  Sparkles,
  ShieldAlert,
  ImageIcon,
  ShieldCheck,
  Target,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { learningMainClass } from "@/components/learning-shell";
import { studyPanelClass, studyPrimaryButtonClass } from "@/components/study-shell";
import { adminApi, authApi, documentsApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import {
  AdminFlashcardMetricsResponse,
  AdminFlashcardReviewItem,
  AdminQuestionItem,
  AdminDocumentFigureRow,
  AdminUserUsageListResponse,
  DocumentOut,
  FigureExtractionDiagnosticsResponse,
  GradingModelConfig,
  MonitoringOverviewResponse,
  QuestionGradingPreviewOut,
  User,
} from "@/types";

const CHART_COLORS = {
  indigo: "#6366f1",
  teal: "#14b8a6",
  rose: "#fb7185",
};

const MONITORING_PAGE_SIZE = 25;

function clampInteger(value: number, min: number, max: number, fallback: number): number {
  if (!Number.isFinite(value)) return fallback;
  return Math.max(min, Math.min(max, Math.trunc(value)));
}

function getApiErrorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data?.detail;
    if (typeof detail === "string" && detail.trim()) return detail;
    if (detail && typeof detail === "object") {
      try {
        return JSON.stringify(detail);
      } catch {
        return "Request failed. Please check your input and try again.";
      }
    }
    return `Request failed with status ${err.response?.status ?? "unknown"}.`;
  }
  if (err instanceof Error && err.message) return err.message;
  return "Request failed. Please try again.";
}

export default function AdminQualityPage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState<string | null>(null);
  const [autoEvaluatingDocument, setAutoEvaluatingDocument] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [bootstrapping, setBootstrapping] = useState(false);
  const [bootstrapMessage, setBootstrapMessage] = useState<string | null>(null);

  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [selectedDoc, setSelectedDoc] = useState<string>("");
  const [reviewedFilter, setReviewedFilter] = useState<"pending" | "reviewed" | "all">("pending");
  const [reviewMode, setReviewMode] = useState<"manual" | "automatic">("manual");
  const [metricsScope, setMetricsScope] = useState<"all" | "selected">("all");

  const [metrics, setMetrics] = useState<AdminFlashcardMetricsResponse | null>(null);
  const [cards, setCards] = useState<AdminFlashcardReviewItem[]>([]);

  const [adminSection, setAdminSection] = useState<
    "monitoring" | "figures" | "grading_model" | "flashcards" | "exam_questions"
  >("grading_model");
  const [figureDiagnostics, setFigureDiagnostics] =
    useState<FigureExtractionDiagnosticsResponse | null>(null);
  const [figuresLoading, setFiguresLoading] = useState(false);
  const [figuresError, setFiguresError] = useState<string | null>(null);
  const [figuresFilter, setFiguresFilter] = useState<"all" | "issues">("issues");
  const [gradingConfig, setGradingConfig] = useState<GradingModelConfig | null>(null);
  const [gradingForm, setGradingForm] = useState({
    borderline_low: "0.60",
    full_credit: "0.82",
    cross_encoder_enabled: true,
    cross_encoder_weight: "0.50",
  });
  const [gradingLoading, setGradingLoading] = useState(false);
  const [gradingSaving, setGradingSaving] = useState(false);
  const [monitoringOverview, setMonitoringOverview] = useState<MonitoringOverviewResponse | null>(null);
  const [monitoringUsers, setMonitoringUsers] = useState<AdminUserUsageListResponse | null>(null);
  const [monitoringLoading, setMonitoringLoading] = useState(false);
  const [monitoringError, setMonitoringError] = useState<string | null>(null);
  const [monitoringOffset, setMonitoringOffset] = useState(0);
  const [examQType, setExamQType] = useState<"" | "mcq" | "short_answer">("");
  const [examQuestions, setExamQuestions] = useState<AdminQuestionItem[]>([]);
  const [examLoading, setExamLoading] = useState(false);
  const [examError, setExamError] = useState<string | null>(null);
  const [questionAliases, setQuestionAliases] = useState<Record<string, string>>({});
  const [questionVerified, setQuestionVerified] = useState<Record<string, boolean>>({});
  const [sampleAnswers, setSampleAnswers] = useState<Record<string, string>>({});
  const [questionPreview, setQuestionPreview] = useState<Record<string, QuestionGradingPreviewOut | null>>({});
  const [questionSubmitting, setQuestionSubmitting] = useState<string | null>(null);
  const [questionPreviewing, setQuestionPreviewing] = useState<string | null>(null);

  const [formState, setFormState] = useState<Record<string, {
    points_awarded: number;
    max_points: number;
    is_correct: boolean;
    feedback: string;
  }>>({});

  async function loadData() {
    const metricsParams = metricsScope === "selected" && selectedDoc
      ? { document_id: selectedDoc }
      : undefined;

    const [metricsRes, docsRes, cardsRes] = await Promise.all([
      adminApi.metrics(metricsParams),
      documentsApi.list(),
      adminApi.listFlashcardsForReview({
        document_id: selectedDoc || undefined,
        reviewed: reviewedFilter === "all" ? undefined : reviewedFilter === "reviewed",
        limit: 40,
        offset: 0,
      }),
    ]);

    setMetrics(metricsRes.data);
    const allDocs = (docsRes.data as DocumentOut[]).filter((d) => d.status === "ready");
    setDocuments(allDocs);
    const listItems = cardsRes.data.items;
    setCards(listItems);

    setFormState((prev) => {
      const next = { ...prev };
      for (const c of listItems) {
        next[c.flashcard_id] = {
          points_awarded: c.points_awarded ?? 0,
          max_points: c.max_points ?? 5,
          is_correct: c.is_correct ?? false,
          feedback: c.feedback ?? "",
        };
      }
      return next;
    });
  }

  useEffect(() => {
    authApi
      .me()
      .then(async (res) => {
        setUser(res.data as User);
      })
      .catch(() => router.push("/login"))
      .finally(() => setLoading(false));
  }, [router]);

  useEffect(() => {
    if (!user?.is_superuser) return;
    loadData().catch(() => {
      setMetrics(null);
      setCards([]);
    });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.is_superuser, selectedDoc, reviewedFilter, metricsScope]);

  const canRenderAdmin = !!user?.is_superuser;

  const difficultyChartData = useMemo(
    () => (metrics?.difficulty_breakdown ?? []).map((d) => ({
      difficulty: d.difficulty,
      accuracy: d.accuracy,
      avgPoints: d.avg_points,
      reviewed: d.reviewed_count,
    })),
    [metrics]
  );

  const dailyChartData = useMemo(
    () => (metrics?.daily_breakdown ?? []).map((d) => ({
      day: d.day,
      accuracy: d.accuracy,
      reviewed: d.reviewed_count,
    })),
    [metrics]
  );

  const topDocumentChartData = useMemo(
    () => (metrics?.document_breakdown ?? []).slice(0, 8).map((d) => ({
      name: d.document_name.length > 24 ? `${d.document_name.slice(0, 24)}...` : d.document_name,
      accuracy: d.accuracy,
      reviewed: d.reviewed_count,
    })),
    [metrics]
  );

  const monitoringDailyChart = useMemo(
    () =>
      (monitoringOverview?.daily_tokens ?? []).map((d) => ({
        day: d.day.slice(5),
        tokens: d.total_tokens,
        calls: d.calls,
      })),
    [monitoringOverview]
  );

  const operationBreakdown = useMemo(() => {
    const raw = monitoringOverview?.by_operation ?? {};
    return Object.entries(raw)
      .map(([name, count]) => ({ name, count }))
      .sort((a, b) => b.count - a.count);
  }, [monitoringOverview]);

  const filteredFigureDocuments = useMemo(() => {
    const docs = figureDiagnostics?.documents ?? [];
    if (figuresFilter === "issues") {
      return docs.filter((d) => d.health !== "ok" && d.health !== "processing");
    }
    return docs;
  }, [figureDiagnostics, figuresFilter]);

  async function bootstrapAdmin() {
    setBootstrapping(true);
    setBootstrapMessage(null);
    try {
      const res = await adminApi.bootstrapAdmin();
      setUser(res.data);
      setBootstrapMessage("Admin access enabled for your account.");
    } catch (err: unknown) {
      setBootstrapMessage("Cannot bootstrap admin. An admin may already exist.");
    } finally {
      setBootstrapping(false);
    }
  }

  async function submitReview(flashcardId: string) {
    if (reviewMode === "automatic") {
      await autoReview(flashcardId);
      return;
    }

    const payload = formState[flashcardId];
    if (!payload) return;

    const maxPoints = clampInteger(Number(payload.max_points), 1, 100, 5);
    const pointsAwarded = clampInteger(Number(payload.points_awarded), 0, maxPoints, 0);

    setSubmitting(flashcardId);
    setActionError(null);
    setActionMessage(null);
    try {
      await adminApi.reviewFlashcard(flashcardId, {
        points_awarded: pointsAwarded,
        max_points: maxPoints,
        is_correct: payload.is_correct,
        feedback: payload.feedback.trim() || null,
      });
      await loadData();
    } catch (err: unknown) {
      setActionError(getApiErrorMessage(err));
    } finally {
      setSubmitting(null);
    }
  }

  async function autoReview(flashcardId: string) {
    const payload = formState[flashcardId];
    const maxPoints = clampInteger(Number(payload?.max_points ?? 5), 1, 100, 5);

    setSubmitting(flashcardId);
    setActionError(null);
    setActionMessage(null);
    try {
      await adminApi.autoReviewFlashcard(flashcardId, { max_points: maxPoints });
      await loadData();
    } catch (err: unknown) {
      setActionError(getApiErrorMessage(err));
    } finally {
      setSubmitting(null);
    }
  }

  async function loadExamQuestions() {
    if (!selectedDoc) {
      setExamQuestions([]);
      setExamError(null);
      return;
    }
    setExamLoading(true);
    setExamError(null);
    try {
      const res = await adminApi.listQuestions({
        document_id: selectedDoc,
        question_type: examQType || undefined,
        limit: 50,
        offset: 0,
      });
      const items = res.data.items;
      setExamQuestions(items);
      const aliases: Record<string, string> = {};
      const verified: Record<string, boolean> = {};
      for (const q of items) {
        aliases[q.id] = (q.grading_aliases ?? []).join("\n");
        verified[q.id] = q.grading_verified;
      }
      setQuestionAliases(aliases);
      setQuestionVerified(verified);
      setQuestionPreview({});
    } catch (err: unknown) {
      setExamError(getApiErrorMessage(err));
      setExamQuestions([]);
    } finally {
      setExamLoading(false);
    }
  }

  function applyGradingConfig(cfg: GradingModelConfig) {
    setGradingConfig(cfg);
    setGradingForm({
      borderline_low: String(cfg.borderline_low),
      full_credit: String(cfg.full_credit),
      cross_encoder_enabled: cfg.cross_encoder_enabled,
      cross_encoder_weight: String(cfg.cross_encoder_weight),
    });
  }

  async function loadGradingModel() {
    setGradingLoading(true);
    setActionError(null);
    try {
      const res = await adminApi.getGradingModel();
      applyGradingConfig(res.data);
    } catch (err: unknown) {
      setActionError(getApiErrorMessage(err));
      setGradingConfig(null);
    } finally {
      setGradingLoading(false);
    }
  }

  async function saveGradingModel() {
    const borderline = Number(gradingForm.borderline_low);
    const full = Number(gradingForm.full_credit);
    const weight = Number(gradingForm.cross_encoder_weight);
    if (!Number.isFinite(borderline) || !Number.isFinite(full) || !Number.isFinite(weight)) {
      setActionError("Grading thresholds must be valid numbers between 0 and 1.");
      return;
    }
    if (full <= borderline) {
      setActionError("Full-credit threshold must be greater than the partial floor.");
      return;
    }
    setGradingSaving(true);
    setActionError(null);
    setActionMessage(null);
    try {
      const res = await adminApi.updateGradingModel({
        borderline_low: borderline,
        full_credit: full,
        cross_encoder_enabled: gradingForm.cross_encoder_enabled,
        cross_encoder_weight: weight,
      });
      applyGradingConfig(res.data);
      setActionMessage("Grading model settings saved. New exams use these values immediately.");
    } catch (err: unknown) {
      setActionError(getApiErrorMessage(err));
    } finally {
      setGradingSaving(false);
    }
  }

  async function loadFigureDiagnostics() {
    setFiguresLoading(true);
    setFiguresError(null);
    try {
      const res = await adminApi.figureExtractionDiagnostics();
      setFigureDiagnostics(res.data);
    } catch (err: unknown) {
      setFiguresError(getApiErrorMessage(err));
      setFigureDiagnostics(null);
    } finally {
      setFiguresLoading(false);
    }
  }

  async function loadMonitoring() {
    setMonitoringLoading(true);
    setMonitoringError(null);
    try {
      const [ov, users] = await Promise.all([
        adminApi.monitoringOverview(),
        adminApi.monitoringUsers({ limit: MONITORING_PAGE_SIZE, offset: monitoringOffset }),
      ]);
      setMonitoringOverview(ov.data);
      setMonitoringUsers(users.data);
    } catch (err: unknown) {
      setMonitoringError(getApiErrorMessage(err));
      setMonitoringOverview(null);
      setMonitoringUsers(null);
    } finally {
      setMonitoringLoading(false);
    }
  }

  useEffect(() => {
    if (!user?.is_superuser || adminSection !== "monitoring") return;
    loadMonitoring().catch(() => {});
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.is_superuser, adminSection, monitoringOffset]);

  useEffect(() => {
    if (!user?.is_superuser || adminSection !== "figures") return;
    loadFigureDiagnostics().catch(() => {});
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.is_superuser, adminSection]);

  useEffect(() => {
    if (!user?.is_superuser || adminSection !== "grading_model") return;
    loadGradingModel().catch(() => {});
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.is_superuser, adminSection]);

  useEffect(() => {
    if (!user?.is_superuser || adminSection !== "exam_questions") return;
    loadExamQuestions().catch(() => {});
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.is_superuser, adminSection, selectedDoc, examQType]);

  async function saveQuestionGrading(questionId: string) {
    const raw = questionAliases[questionId] ?? "";
    const grading_aliases = raw
      .split(/\r?\n/)
      .map((s) => s.trim())
      .filter(Boolean);
    setQuestionSubmitting(questionId);
    setExamError(null);
    try {
      await adminApi.updateQuestionGrading(questionId, {
        grading_aliases,
        grading_verified: questionVerified[questionId] ?? false,
      });
      await loadExamQuestions();
    } catch (err: unknown) {
      setExamError(getApiErrorMessage(err));
    } finally {
      setQuestionSubmitting(null);
    }
  }

  async function runGradingPreview(questionId: string) {
    setQuestionPreviewing(questionId);
    setExamError(null);
    try {
      const res = await adminApi.previewQuestionGrading(questionId, {
        sample_student_answer: sampleAnswers[questionId] ?? "",
      });
      setQuestionPreview((prev) => ({ ...prev, [questionId]: res.data }));
    } catch (err: unknown) {
      setExamError(getApiErrorMessage(err));
    } finally {
      setQuestionPreviewing(null);
    }
  }

  async function autoReviewWholeDocument() {
    if (!selectedDoc) {
      setActionError("Select a document first to run automatic evaluation.");
      return;
    }

    const sample = cards[0] ? formState[cards[0].flashcard_id] : undefined;
    const maxPoints = clampInteger(Number(sample?.max_points ?? 5), 1, 100, 5);

    setAutoEvaluatingDocument(true);
    setActionError(null);
    setActionMessage(null);
    try {
      const res = await adminApi.autoReviewDocument(selectedDoc, {
        max_points: maxPoints,
        only_pending: false,
      });
      await loadData();
      const { processed, total_flashcards, failed } = res.data;
      setActionMessage(`Auto evaluation completed: ${processed}/${total_flashcards} processed${failed ? `, ${failed} failed` : ""}.`);
    } catch (err: unknown) {
      setActionError(getApiErrorMessage(err));
    } finally {
      setAutoEvaluatingDocument(false);
    }
  }

  if (loading) {
    return (
      <div className="min-h-screen relative flex items-center justify-center text-study-cream">
        <Loader2 className="relative z-10 h-8 w-8 animate-spin text-study-sage" />
      </div>
    );
  }

  if (!canRenderAdmin) {
    return (
      <div className="min-h-screen relative text-study-cream">
        <div className="relative z-10 max-w-2xl mx-auto px-4 py-14">
          <button
            onClick={() => router.push("/dashboard")}
            className="mb-6 flex items-center gap-2 text-study-cream-muted hover:text-study-sage transition-colors"
          >
            <ArrowLeft className="h-4 w-4" /> Back to dashboard
          </button>

          <div className={`p-6 ${studyPanelClass()}`}>
            <div className="flex items-center gap-2 mb-3 text-rose-300">
              <ShieldAlert className="h-5 w-5" />
              <h1 className="font-study-display text-lg font-semibold text-study-cream">Admin Access Required</h1>
            </div>
            <p className="text-sm text-study-cream-muted leading-relaxed">
              This page is restricted to admin users. If this is your first setup, you can bootstrap the first admin account once.
            </p>
            <button
              onClick={bootstrapAdmin}
              disabled={bootstrapping}
              className={`mt-5 ${studyPrimaryButtonClass(bootstrapping)}`}
            >
              {bootstrapping ? "Enabling admin..." : "Bootstrap My Account As Admin"}
            </button>
            {bootstrapMessage && <p className="mt-3 text-sm text-study-cream">{bootstrapMessage}</p>}
          </div>
        </div>
      </div>
    );
  }

  return (
      <main className={cn(learningMainClass, "space-y-6")}>
        <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full border border-slate-300 text-slate-600 text-xs uppercase tracking-wide bg-slate-100">
            <ShieldCheck className="h-4 w-4 text-blue-600" /> Admin quality console
        </div>

        <div
          className="inline-flex rounded-xl border border-white/15 p-1 gap-1 flex-wrap"
          style={{ background: "rgba(0,0,0,0.25)" }}
        >
          <button
            type="button"
            onClick={() => {
              setMonitoringOffset(0);
              setAdminSection("monitoring");
            }}
            className={`px-4 py-2 rounded-lg text-sm font-semibold transition-colors inline-flex items-center gap-2 ${
              adminSection === "monitoring"
                ? "bg-emerald-600 text-white"
                : "text-white/60 hover:text-white/90"
            }`}
          >
            <BarChart3 className="h-4 w-4" />
            Monitoring
          </button>
          <button
            type="button"
            onClick={() => setAdminSection("figures")}
            className={`px-4 py-2 rounded-lg text-sm font-semibold transition-colors inline-flex items-center gap-2 ${
              adminSection === "figures"
                ? "bg-cyan-600 text-white"
                : "text-white/60 hover:text-white/90"
            }`}
          >
            <ImageIcon className="h-4 w-4" />
            Figure extraction
          </button>
          <button
            type="button"
            onClick={() => setAdminSection("grading_model")}
            className={`px-4 py-2 rounded-lg text-sm font-semibold transition-colors inline-flex items-center gap-2 ${
              adminSection === "grading_model"
                ? "bg-amber-600 text-white"
                : "text-white/60 hover:text-white/90"
            }`}
          >
            <SlidersHorizontal className="h-4 w-4" />
            Grading model
          </button>
          <button
            type="button"
            onClick={() => setAdminSection("flashcards")}
            className={`px-4 py-2 rounded-lg text-sm font-semibold transition-colors ${
              adminSection === "flashcards"
                ? "bg-indigo-600 text-white"
                : "text-white/60 hover:text-white/90"
            }`}
          >
            Flashcard reviews
          </button>
          <button
            type="button"
            onClick={() => setAdminSection("exam_questions")}
            className={`px-4 py-2 rounded-lg text-sm font-semibold transition-colors flex items-center gap-2 ${
              adminSection === "exam_questions"
                ? "bg-violet-600 text-white"
                : "text-white/60 hover:text-white/90"
            }`}
          >
            <ClipboardList className="h-4 w-4" />
            Exam questions &amp; grading
          </button>
        </div>

        {(actionError || actionMessage) && adminSection === "grading_model" && (
          <div className="space-y-2">
            {actionError && (
              <div className="rounded-lg border border-rose-400/35 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
                {actionError}
              </div>
            )}
            {actionMessage && (
              <div className="rounded-lg border border-emerald-400/35 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-200">
                {actionMessage}
              </div>
            )}
          </div>
        )}

        {adminSection === "grading_model" && (
          <section className="space-y-6">
            <div className="rounded-xl border border-amber-500/25 px-4 py-3 text-sm text-white/65" style={{ background: "rgba(245,158,11,0.08)" }}>
              <span className="text-white/90 font-medium">Learnova Grading Model v1</span> — exam short answers
              use bi-encoder cosine + optional cross-encoder blend, then a three-zone score curve. No generative LLM at grade time.
              Settings below are saved to the server and apply to the next submit / preview.
            </div>

            {gradingLoading && !gradingConfig && (
              <p className="text-sm text-white/55 flex items-center gap-2">
                <Loader2 className="h-4 w-4 animate-spin" /> Loading grading model…
              </p>
            )}

            {gradingConfig && (
              <>
                <section className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
                  <MetricTile label="Model version" value={gradingConfig.model_version} />
                  <MetricTile label="Partial floor" value={gradingConfig.borderline_low} />
                  <MetricTile label="Full credit" value={gradingConfig.full_credit} />
                  <MetricTile
                    label="Cross-encoder"
                    value={gradingConfig.cross_encoder_enabled ? "On" : "Off"}
                  />
                  <MetricTile label="CE blend weight" value={gradingConfig.cross_encoder_weight} />
                </section>

                <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className={`rounded-2xl p-4 space-y-3 ${studyPanelClass()}`}>
                    <h2 className="text-white font-semibold text-sm">Decision curve</h2>
                    <p className="text-xs text-white/50">
                      Combined similarity &lt; partial floor → 0 pts · ≥ full credit → 1 pt · between → linear partial.
                    </p>
                    <label className="block text-xs text-white/55">
                      Partial floor (0–1)
                      <input
                        type="number"
                        step="0.01"
                        min={0}
                        max={1}
                        value={gradingForm.borderline_low}
                        onChange={(e) =>
                          setGradingForm((f) => ({ ...f, borderline_low: e.target.value }))
                        }
                        className="mt-1 w-full px-3 py-2 rounded-lg bg-black/30 border border-white/20 text-white text-sm"
                      />
                    </label>
                    <label className="block text-xs text-white/55">
                      Full credit threshold (0–1)
                      <input
                        type="number"
                        step="0.01"
                        min={0}
                        max={1}
                        value={gradingForm.full_credit}
                        onChange={(e) =>
                          setGradingForm((f) => ({ ...f, full_credit: e.target.value }))
                        }
                        className="mt-1 w-full px-3 py-2 rounded-lg bg-black/30 border border-white/20 text-white text-sm"
                      />
                    </label>
                  </div>

                  <div className={`rounded-2xl p-4 space-y-3 ${studyPanelClass()}`}>
                    <h2 className="text-white font-semibold text-sm">Hybrid scorer</h2>
                    <p className="text-xs text-white/50">
                      combined = (1 − w) × cosine + w × cross-encoder (sigmoid-normalized)
                    </p>
                    <label className="inline-flex items-center gap-2 text-sm text-white/75">
                      <input
                        type="checkbox"
                        checked={gradingForm.cross_encoder_enabled}
                        onChange={(e) =>
                          setGradingForm((f) => ({
                            ...f,
                            cross_encoder_enabled: e.target.checked,
                          }))
                        }
                      />
                      Enable cross-encoder ({gradingConfig.reranker_model})
                    </label>
                    <label className="block text-xs text-white/55">
                      Cross-encoder weight w (0–1)
                      <input
                        type="number"
                        step="0.05"
                        min={0}
                        max={1}
                        value={gradingForm.cross_encoder_weight}
                        onChange={(e) =>
                          setGradingForm((f) => ({ ...f, cross_encoder_weight: e.target.value }))
                        }
                        className="mt-1 w-full px-3 py-2 rounded-lg bg-black/30 border border-white/20 text-white text-sm"
                      />
                    </label>
                    <p className="text-xs text-white/40">
                      Bi-encoder: <span className="text-amber-200/90">{gradingConfig.embedding_model}</span>
                    </p>
                  </div>
                </section>

                <div className="flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    onClick={() => saveGradingModel()}
                    disabled={gradingSaving}
                    className={cn(studyPrimaryButtonClass, "inline-flex items-center gap-2")}
                  >
                    {gradingSaving ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Save className="h-4 w-4" />
                    )}
                    Save grading model
                  </button>
                  <button
                    type="button"
                    onClick={() => loadGradingModel()}
                    disabled={gradingLoading}
                    className="px-4 py-2 rounded-lg border border-white/20 text-sm text-white/70 hover:text-white"
                  >
                    Reload
                  </button>
                  {gradingConfig.updated_at && (
                    <span className="text-xs text-white/40">
                      Last saved: {new Date(gradingConfig.updated_at).toLocaleString()}
                    </span>
                  )}
                </div>
              </>
            )}
          </section>
        )}

        {adminSection === "monitoring" && (
          <section className="space-y-6">
            <div className="rounded-xl border border-white/10 px-4 py-3 text-sm text-white/65" style={{ background: "rgba(255,255,255,0.04)" }}>
              <span className="text-white/90 font-medium">LLM usage scope:</span> totals reflect recorded chat completions from study-generation flows (summaries, flashcards, questions). Other features can be wired to the same logger over time.
            </div>
            {monitoringError && (
              <div className="rounded-lg border border-rose-400/35 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
                {monitoringError}
              </div>
            )}
            {monitoringLoading && !monitoringOverview && (
              <div className="flex items-center gap-2 text-sm text-white/55">
                <Loader2 className="h-4 w-4 animate-spin" /> Loading monitoring data…
              </div>
            )}
            {monitoringOverview && (
              <>
                <section className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
                  <MetricTile label="Registered users" value={monitoringOverview.total_users} />
                  <MetricTile label="Active users" value={monitoringOverview.active_users} />
                  <MetricTile label="LLM calls (all)" value={monitoringOverview.total_llm_calls} />
                  <MetricTile
                    label="Tokens (all time)"
                    value={monitoringOverview.total_tokens.toLocaleString()}
                  />
                  <MetricTile
                    label="Tokens (30d)"
                    value={monitoringOverview.tokens_last_30_days.toLocaleString()}
                  />
                  <MetricTile label="Calls (30d)" value={monitoringOverview.calls_last_30_days} />
                </section>
                <section className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <MetricTile
                    label="Prompt tokens"
                    value={monitoringOverview.total_prompt_tokens.toLocaleString()}
                  />
                  <MetricTile
                    label="Completion tokens"
                    value={monitoringOverview.total_completion_tokens.toLocaleString()}
                  />
                  <MetricTile
                    label="Total (prompt + completion)"
                    value={monitoringOverview.total_tokens.toLocaleString()}
                  />
                </section>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <ChartPanel title="Daily tokens & calls (14 days)">
                    <ResponsiveContainer width="100%" height={260}>
                      <ComposedChart data={monitoringDailyChart}>
                        <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                        <XAxis dataKey="day" tick={{ fill: "rgba(255,255,255,0.6)", fontSize: 11 }} />
                        <YAxis
                          yAxisId="left"
                          tick={{ fill: "rgba(255,255,255,0.6)", fontSize: 11 }}
                          tickFormatter={(v) => (v >= 1e6 ? `${(v / 1e6).toFixed(1)}M` : String(v))}
                        />
                        <YAxis
                          yAxisId="right"
                          orientation="right"
                          tick={{ fill: "rgba(255,255,255,0.6)", fontSize: 11 }}
                        />
                        <Tooltip
                          formatter={(value: number | string, name: string) => [
                            typeof value === "number" ? value.toLocaleString() : value,
                            name === "tokens" ? "Tokens" : "Calls",
                          ]}
                        />
                        <Line
                          yAxisId="left"
                          type="monotone"
                          dataKey="tokens"
                          name="tokens"
                          stroke={CHART_COLORS.indigo}
                          strokeWidth={2}
                          dot={false}
                        />
                        <Line
                          yAxisId="right"
                          type="monotone"
                          dataKey="calls"
                          name="calls"
                          stroke={CHART_COLORS.teal}
                          strokeWidth={2}
                          dot={false}
                        />
                      </ComposedChart>
                    </ResponsiveContainer>
                  </ChartPanel>

                  <ChartPanel title="Calls by operation">
                    {operationBreakdown.length === 0 ? (
                      <p className="text-sm text-white/45 py-8 text-center">No LLM calls logged yet.</p>
                    ) : (
                      <ResponsiveContainer width="100%" height={260}>
                        <BarChart data={operationBreakdown} layout="vertical" margin={{ left: 8, right: 16 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                          <XAxis type="number" tick={{ fill: "rgba(255,255,255,0.6)", fontSize: 11 }} />
                          <YAxis
                            dataKey="name"
                            type="category"
                            width={130}
                            tick={{ fill: "rgba(255,255,255,0.55)", fontSize: 10 }}
                          />
                          <Tooltip />
                          <Bar dataKey="count" fill={CHART_COLORS.rose} radius={[0, 6, 6, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    )}
                  </ChartPanel>
                </div>

                <section className="rounded-2xl border border-white/10 overflow-hidden" style={{ background: "rgba(255,255,255,0.04)" }}>
                  <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-white/10">
                    <h2 className="text-white font-semibold inline-flex items-center gap-2">
                      <Users className="h-5 w-5 text-emerald-300" />
                      Users &amp; cumulative LLM usage
                    </h2>
                    {monitoringUsers && (
                      <span className="text-xs text-white/45">
                        {monitoringUsers.offset + 1}–
                        {monitoringUsers.offset + monitoringUsers.items.length} of {monitoringUsers.total_users}
                      </span>
                    )}
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="text-left text-white/45 border-b border-white/10">
                          <th className="px-4 py-2 font-medium">Email</th>
                          <th className="px-4 py-2 font-medium">Username</th>
                          <th className="px-4 py-2 font-medium">Active</th>
                          <th className="px-4 py-2 font-medium text-right">LLM calls</th>
                          <th className="px-4 py-2 font-medium text-right">LLM tokens</th>
                          <th className="px-4 py-2 font-medium">Joined</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(monitoringUsers?.items ?? []).map((row) => (
                          <tr key={row.user_id} className="border-b border-white/[0.06] text-white/80">
                            <td className="px-4 py-2.5">{row.email}</td>
                            <td className="px-4 py-2.5">{row.username}</td>
                            <td className="px-4 py-2.5">{row.is_active ? "Yes" : "No"}</td>
                            <td className="px-4 py-2.5 text-right font-mono text-white/90">{row.llm_calls_total}</td>
                            <td className="px-4 py-2.5 text-right font-mono text-white/90">
                              {row.llm_tokens_total.toLocaleString()}
                            </td>
                            <td className="px-4 py-2.5 text-white/55 whitespace-nowrap">
                              {new Date(row.created_at).toLocaleDateString()}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {monitoringUsers && monitoringUsers.total_users > MONITORING_PAGE_SIZE && (
                    <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-t border-white/10">
                      <button
                        type="button"
                        disabled={monitoringOffset <= 0 || monitoringLoading}
                        onClick={() => setMonitoringOffset((o) => Math.max(0, o - MONITORING_PAGE_SIZE))}
                        className="px-3 py-1.5 rounded-lg bg-white/10 text-white text-xs font-semibold disabled:opacity-40"
                      >
                        Previous
                      </button>
                      <button
                        type="button"
                        disabled={
                          monitoringLoading ||
                          monitoringOffset + monitoringUsers.items.length >= monitoringUsers.total_users
                        }
                        onClick={() => setMonitoringOffset((o) => o + MONITORING_PAGE_SIZE)}
                        className="px-3 py-1.5 rounded-lg bg-white/10 text-white text-xs font-semibold disabled:opacity-40"
                      >
                        Next
                      </button>
                    </div>
                  )}
                </section>
              </>
            )}
          </section>
        )}

        {adminSection === "figures" && (
          <section className="space-y-6">
            <div
              className="rounded-xl border border-cyan-500/25 px-4 py-3 text-sm text-white/65"
              style={{ background: "rgba(6,182,212,0.08)" }}
            >
              <span className="text-white/90 font-medium">Figure extraction diagnostics</span> — counts come
              from the database after PDF ingestion finishes (<code className="text-cyan-200/90">status: ready</code>
              ). Upload API returns 0 until background processing completes. Use this table to spot courses with
              no figures, missing files on disk, or empty OCR.
            </div>
            {figuresError && (
              <div className="rounded-lg border border-rose-400/35 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
                {figuresError}
              </div>
            )}
            {figuresLoading && !figureDiagnostics && (
              <div className="flex items-center gap-2 text-sm text-white/55">
                <Loader2 className="h-4 w-4 animate-spin" /> Loading figure diagnostics…
              </div>
            )}
            {figureDiagnostics && (
              <>
                <section
                  className="rounded-xl border border-white/10 px-4 py-3 space-y-3"
                  style={{ background: "rgba(255,255,255,0.04)" }}
                >
                  <h3 className="text-sm font-semibold text-white/90">Backend pipeline (this server)</h3>
                  <div className="flex flex-wrap gap-2">
                    <PipelineBadge
                      label="OCR"
                      ok={figureDiagnostics.pipeline.ocr_ready}
                      detail={figureDiagnostics.pipeline.ocr_engine}
                    />
                    <PipelineBadge
                      label="PaddleOCR pkg"
                      ok={figureDiagnostics.pipeline.paddleocr_installed}
                    />
                    <PipelineBadge
                      label="pytesseract pkg"
                      ok={figureDiagnostics.pipeline.pytesseract_installed}
                    />
                    {figureDiagnostics.pipeline.pytesseract_installed && (
                      <PipelineBadge
                        label="Tesseract.exe"
                        ok={figureDiagnostics.pipeline.tesseract_binary === true}
                      />
                    )}
                    <PipelineBadge
                      label="Surya layout"
                      ok={figureDiagnostics.pipeline.surya_importable}
                      detail={
                        figureDiagnostics.pipeline.surya_layout_enabled
                          ? figureDiagnostics.pipeline.surya_importable
                            ? "on"
                            : "unavailable"
                          : "disabled"
                      }
                    />
                    <PipelineBadge
                      label="Bitmap fallback"
                      ok={figureDiagnostics.pipeline.bitmap_fallback}
                    />
                  </div>
                  <ul className="text-xs text-white/55 space-y-1 list-disc pl-4">
                    {figureDiagnostics.pipeline.notes.map((note, i) => (
                      <li key={i}>{note}</li>
                    ))}
                  </ul>
                </section>
                <section className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
                  <MetricTile label="Total figures" value={figureDiagnostics.overview.total_figures} />
                  <MetricTile
                    label="With OCR (≥10 chars)"
                    value={figureDiagnostics.overview.figures_with_ocr}
                  />
                  <MetricTile
                    label="Without OCR"
                    value={figureDiagnostics.overview.figures_without_ocr}
                  />
                  <MetricTile
                    label="Figure chunks"
                    value={figureDiagnostics.overview.total_figure_chunks}
                  />
                  <MetricTile
                    label="Ready, 0 figures"
                    value={figureDiagnostics.overview.documents_ready_zero_figures}
                  />
                  <MetricTile label="Documents" value={figureDiagnostics.overview.total_documents} />
                  <MetricTile label="Ready" value={figureDiagnostics.overview.documents_ready} />
                  <MetricTile label="Processing" value={figureDiagnostics.overview.documents_processing} />
                  <MetricTile label="Errors" value={figureDiagnostics.overview.documents_error} />
                  <MetricTile
                    label="Missing path (DB)"
                    value={figureDiagnostics.overview.figures_missing_image_path}
                  />
                  <MetricTile
                    label="Missing file (disk)"
                    value={figureDiagnostics.overview.figures_file_missing_on_disk}
                  />
                </section>

                <section
                  className="rounded-2xl border border-white/10 overflow-hidden"
                  style={{ background: "rgba(255,255,255,0.04)" }}
                >
                  <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-white/10">
                    <h2 className="text-white font-semibold inline-flex items-center gap-2">
                      <ImageIcon className="h-5 w-5 text-cyan-300" />
                      Per-document figures
                    </h2>
                    <div className="flex flex-wrap items-center gap-2">
                      <div className="inline-flex rounded-lg border border-white/15 p-0.5 text-xs">
                        <button
                          type="button"
                          onClick={() => setFiguresFilter("issues")}
                          className={`px-3 py-1.5 rounded-md font-semibold transition-colors ${
                            figuresFilter === "issues"
                              ? "bg-cyan-600 text-white"
                              : "text-white/55 hover:text-white/85"
                          }`}
                        >
                          Issues only
                        </button>
                        <button
                          type="button"
                          onClick={() => setFiguresFilter("all")}
                          className={`px-3 py-1.5 rounded-md font-semibold transition-colors ${
                            figuresFilter === "all"
                              ? "bg-cyan-600 text-white"
                              : "text-white/55 hover:text-white/85"
                          }`}
                        >
                          All documents
                        </button>
                      </div>
                      <button
                        type="button"
                        disabled={figuresLoading}
                        onClick={() => loadFigureDiagnostics()}
                        className="px-3 py-1.5 rounded-lg bg-white/10 text-white text-xs font-semibold disabled:opacity-40 inline-flex items-center gap-1.5"
                      >
                        {figuresLoading ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : null}
                        Refresh
                      </button>
                      <span className="text-xs text-white/45">
                        {filteredFigureDocuments.length} row
                        {filteredFigureDocuments.length === 1 ? "" : "s"}
                      </span>
                    </div>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm min-w-[960px]">
                      <thead>
                        <tr className="text-left text-white/45 border-b border-white/10">
                          <th className="px-4 py-2 font-medium">Course</th>
                          <th className="px-4 py-2 font-medium">Owner</th>
                          <th className="px-4 py-2 font-medium">Status</th>
                          <th className="px-4 py-2 font-medium text-right">Pages</th>
                          <th className="px-4 py-2 font-medium text-right">Figures</th>
                          <th className="px-4 py-2 font-medium text-right">OCR</th>
                          <th className="px-4 py-2 font-medium text-right">Chunks</th>
                          <th className="px-4 py-2 font-medium text-right">Disk miss</th>
                          <th className="px-4 py-2 font-medium">Health</th>
                          <th className="px-4 py-2 font-medium min-w-[220px]">Hint</th>
                        </tr>
                      </thead>
                      <tbody>
                        {filteredFigureDocuments.length === 0 ? (
                          <tr>
                            <td colSpan={10} className="px-4 py-8 text-center text-white/45">
                              {figuresFilter === "issues"
                                ? "No documents with figure issues."
                                : "No documents uploaded yet."}
                            </td>
                          </tr>
                        ) : (
                          filteredFigureDocuments.map((row: AdminDocumentFigureRow) => (
                            <tr
                              key={row.document_id}
                              className="border-b border-white/[0.06] text-white/80 align-top"
                            >
                              <td className="px-4 py-2.5 max-w-[200px]">
                                <div className="truncate font-medium text-white/90" title={row.original_filename}>
                                  {row.original_filename}
                                </div>
                                <div className="text-[10px] text-white/35 font-mono truncate" title={row.document_id}>
                                  {row.document_id}
                                </div>
                              </td>
                              <td className="px-4 py-2.5 text-white/70">{row.owner_email}</td>
                              <td className="px-4 py-2.5">
                                <span className="text-xs uppercase tracking-wide text-white/55">{row.status}</span>
                                {row.error_message && (
                                  <p className="text-[11px] text-rose-300/90 mt-1 max-w-[180px]" title={row.error_message}>
                                    {row.error_message}
                                  </p>
                                )}
                              </td>
                              <td className="px-4 py-2.5 text-right font-mono">{row.page_count}</td>
                              <td className="px-4 py-2.5 text-right font-mono text-cyan-200/95">{row.figure_count}</td>
                              <td className="px-4 py-2.5 text-right font-mono">
                                <span className="text-emerald-300/90">{row.figures_with_ocr}</span>
                                {row.figures_without_ocr > 0 && (
                                  <span className="text-amber-300/80"> / {row.figures_without_ocr}</span>
                                )}
                              </td>
                              <td className="px-4 py-2.5 text-right font-mono">{row.figure_chunk_count}</td>
                              <td className="px-4 py-2.5 text-right font-mono">
                                {row.figures_file_missing_on_disk > 0 ? (
                                  <span className="text-rose-300">{row.figures_file_missing_on_disk}</span>
                                ) : (
                                  "0"
                                )}
                              </td>
                              <td className="px-4 py-2.5">
                                <FigureHealthBadge health={row.health} />
                              </td>
                              <td className="px-4 py-2.5 text-white/55 text-xs leading-relaxed">
                                {row.diagnostic_hint}
                              </td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </section>
              </>
            )}
          </section>
        )}

        {adminSection === "flashcards" && (
          <div className="space-y-6">
        <section className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <MetricTile label="Total Flashcards" value={metrics?.total_flashcards ?? 0} />
          <MetricTile label="Reviewed" value={metrics?.reviewed_flashcards ?? 0} />
          <MetricTile label="Accuracy" value={`${(metrics?.accuracy ?? 0).toFixed(1)}%`} />
          <MetricTile label="Avg Points" value={`${(metrics?.avg_points_percent ?? 0).toFixed(1)}%`} />
        </section>

        <section className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <ChartPanel title="Accuracy by Difficulty">
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={difficultyChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                <XAxis dataKey="difficulty" tick={{ fill: "rgba(255,255,255,0.6)", fontSize: 12 }} />
                <YAxis tick={{ fill: "rgba(255,255,255,0.6)", fontSize: 12 }} domain={[0, 100]} />
                <Tooltip />
                <Bar dataKey="accuracy" fill={CHART_COLORS.indigo} radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </ChartPanel>

          <ChartPanel title="Daily Accuracy Trend">
            <ResponsiveContainer width="100%" height={220}>
              <LineChart data={dailyChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                <XAxis dataKey="day" tick={{ fill: "rgba(255,255,255,0.6)", fontSize: 11 }} />
                <YAxis tick={{ fill: "rgba(255,255,255,0.6)", fontSize: 12 }} domain={[0, 100]} />
                <Tooltip />
                <Line type="monotone" dataKey="accuracy" stroke={CHART_COLORS.teal} strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </ChartPanel>

          <ChartPanel title="Top Documents by Accuracy">
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={topDocumentChartData} layout="vertical" margin={{ left: 24 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                <XAxis type="number" tick={{ fill: "rgba(255,255,255,0.6)", fontSize: 12 }} domain={[0, 100]} />
                <YAxis dataKey="name" type="category" tick={{ fill: "rgba(255,255,255,0.6)", fontSize: 11 }} width={130} />
                <Tooltip />
                <Bar dataKey="accuracy" fill={CHART_COLORS.rose} radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </ChartPanel>
        </section>

        <section className="rounded-2xl border border-white/10 p-4" style={{ background: "rgba(255,255,255,0.05)" }}>
          <div className="flex flex-wrap items-center gap-3 mb-4">
            <h2 className="text-white font-semibold">Flashcard Reviews</h2>
            <select
              value={selectedDoc}
              onChange={(e) => setSelectedDoc(e.target.value)}
              className="px-3 py-2 rounded-lg bg-black/30 border border-white/20 text-sm text-white"
            >
              <option value="">All documents</option>
              {documents.map((d) => (
                <option key={d.id} value={d.id}>{d.original_filename}</option>
              ))}
            </select>

            <div className="inline-flex rounded-lg border border-white/20 overflow-hidden text-xs">
              <button
                onClick={() => setMetricsScope("all")}
                className={`px-3 py-2 ${metricsScope === "all" ? "bg-rose-600 text-white" : "bg-black/30 text-white/70"}`}
              >
                Metrics: All
              </button>
              <button
                onClick={() => setMetricsScope("selected")}
                className={`px-3 py-2 ${metricsScope === "selected" ? "bg-rose-600 text-white" : "bg-black/30 text-white/70"}`}
              >
                Metrics: Selected
              </button>
            </div>

            <select
              value={reviewedFilter}
              onChange={(e) => setReviewedFilter(e.target.value as "pending" | "reviewed" | "all")}
              className="px-3 py-2 rounded-lg bg-black/30 border border-white/20 text-sm text-white"
            >
              <option value="pending">Pending</option>
              <option value="reviewed">Reviewed</option>
              <option value="all">All</option>
            </select>

            <div className="inline-flex rounded-lg border border-white/20 overflow-hidden text-xs">
              <button
                onClick={() => setReviewMode("manual")}
                className={`px-3 py-2 ${reviewMode === "manual" ? "bg-indigo-600 text-white" : "bg-black/30 text-white/70"}`}
              >
                Manual
              </button>
              <button
                onClick={() => setReviewMode("automatic")}
                className={`px-3 py-2 ${reviewMode === "automatic" ? "bg-teal-600 text-white" : "bg-black/30 text-white/70"}`}
              >
                Automatic (Groq)
              </button>
            </div>

            <button
              onClick={autoReviewWholeDocument}
              disabled={autoEvaluatingDocument || !selectedDoc}
              className="inline-flex items-center gap-2 px-3 py-2 rounded-lg bg-teal-700 hover:bg-teal-600 text-white text-xs font-semibold disabled:opacity-60"
              title={selectedDoc ? "Auto evaluate every flashcard in this document" : "Select a document first"}
            >
              {autoEvaluatingDocument ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              Auto Evaluate Whole Document
            </button>
          </div>

          <div className="space-y-3">
            {actionError && (
              <div className="rounded-lg border border-rose-400/35 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
                {actionError}
              </div>
            )}
            {actionMessage && (
              <div className="rounded-lg border border-teal-400/35 bg-teal-500/10 px-3 py-2 text-sm text-teal-200">
                {actionMessage}
              </div>
            )}
            {cards.length === 0 && (
              <p className="text-sm text-white/60">No flashcards found for this filter.</p>
            )}
            {cards.map((c) => {
              const state = formState[c.flashcard_id] ?? {
                points_awarded: 0,
                max_points: 5,
                is_correct: false,
                feedback: "",
              };
              return (
                <article key={c.flashcard_id} className="rounded-xl border border-white/10 p-4" style={{ background: "rgba(8,10,24,0.6)" }}>
                  <div className="flex items-start justify-between gap-4">
                    <div className="min-w-0">
                      <p className="text-xs text-white/40 mb-1">{c.document_name}</p>
                      <h3 className="text-sm font-semibold text-white/90 leading-relaxed">{c.front}</h3>
                      <p className="text-sm text-white/60 mt-1">{c.back}</p>
                    </div>
                    <span className="text-xs px-2 py-1 rounded-full border border-white/20 text-white/70 shrink-0">{c.difficulty}</span>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-4 gap-3 mt-4">
                    <label className="text-xs text-white/60">
                      Points
                      <input
                        type="number"
                        min={0}
                        max={state.max_points}
                        value={state.points_awarded}
                        onChange={(e) => setFormState((prev) => ({
                          ...prev,
                          [c.flashcard_id]: {
                            ...state,
                            points_awarded: Number(e.target.value),
                          },
                        }))}
                        className="mt-1 w-full px-2 py-2 rounded-md bg-black/30 border border-white/20 text-white"
                      />
                    </label>

                    <label className="text-xs text-white/60">
                      Max Points
                      <input
                        type="number"
                        min={1}
                        value={state.max_points}
                        onChange={(e) => setFormState((prev) => ({
                          ...prev,
                          [c.flashcard_id]: {
                            ...state,
                            max_points: Number(e.target.value),
                          },
                        }))}
                        className="mt-1 w-full px-2 py-2 rounded-md bg-black/30 border border-white/20 text-white"
                      />
                    </label>

                    <label className="text-xs text-white/60 md:col-span-2">
                      Feedback
                      <input
                        type="text"
                        value={state.feedback}
                        onChange={(e) => setFormState((prev) => ({
                          ...prev,
                          [c.flashcard_id]: {
                            ...state,
                            feedback: e.target.value,
                          },
                        }))}
                        className="mt-1 w-full px-2 py-2 rounded-md bg-black/30 border border-white/20 text-white"
                        placeholder="Optional feedback"
                      />
                    </label>
                  </div>

                  <div className="flex items-center justify-between mt-3">
                    <div className="flex items-center gap-3 text-sm">
                      <label className="inline-flex items-center gap-2 text-white/70">
                        <input
                          type="radio"
                          checked={state.is_correct === true}
                          onChange={() => setFormState((prev) => ({
                            ...prev,
                            [c.flashcard_id]: {
                              ...state,
                              is_correct: true,
                            },
                          }))}
                        />
                        Correct
                      </label>
                      <label className="inline-flex items-center gap-2 text-white/70">
                        <input
                          type="radio"
                          checked={state.is_correct === false}
                          onChange={() => setFormState((prev) => ({
                            ...prev,
                            [c.flashcard_id]: {
                              ...state,
                              is_correct: false,
                            },
                          }))}
                        />
                        Incorrect
                      </label>
                    </div>

                    <button
                      onClick={() => submitReview(c.flashcard_id)}
                      disabled={submitting === c.flashcard_id}
                      className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-lg text-white text-sm font-semibold disabled:opacity-60 ${reviewMode === "automatic" ? "bg-teal-600 hover:bg-teal-500" : "bg-indigo-600 hover:bg-indigo-500"}`}
                    >
                      {submitting === c.flashcard_id ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        reviewMode === "automatic" ? <Sparkles className="h-4 w-4" /> : <CheckCircle2 className="h-4 w-4" />
                      )}
                      {reviewMode === "automatic" ? "Auto Evaluate" : "Save Review"}
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        </section>
        </div>
        )}

        {adminSection === "exam_questions" && (
          <section className="rounded-2xl border border-violet-500/25 p-4 space-y-4" style={{ background: "rgba(99,102,241,0.06)" }}>
            <h2 className="text-white font-semibold flex items-center gap-2">
              <ClipboardList className="h-5 w-5 text-violet-300" />
              Exam question bank — grading QA
            </h2>
            <p className="text-sm text-white/55 max-w-3xl">
              Choose a course below, then review its exam bank. For <span className="text-white/80">short answer</span> items, add acceptable paraphrases (one per line); auto-grading uses the best embedding match vs the key answer and these lines. Use <span className="text-violet-200 font-semibold">Run grading check</span> to see similarity breakdown and whether the pipeline would under-score (LLM is not used for exams—only embeddings).
            </p>
            <div className="flex flex-wrap items-end gap-3">
              <label className="flex flex-col gap-1 text-xs text-white/50">
                Course
                <select
                  value={selectedDoc}
                  onChange={(e) => setSelectedDoc(e.target.value)}
                  className="min-w-[220px] px-3 py-2 rounded-lg bg-black/30 border border-violet-500/35 text-sm text-white"
                >
                  <option value="">Choose a course…</option>
                  {documents.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.original_filename}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-xs text-white/50">
                Question type
                <select
                  value={examQType}
                  onChange={(e) => setExamQType(e.target.value as "" | "mcq" | "short_answer")}
                  className="px-3 py-2 rounded-lg bg-black/30 border border-white/20 text-sm text-white"
                >
                  <option value="">All question types</option>
                  <option value="mcq">MCQ only</option>
                  <option value="short_answer">Short answer only</option>
                </select>
              </label>
              <button
                type="button"
                onClick={() => loadExamQuestions()}
                disabled={examLoading || !selectedDoc}
                className="px-3 py-2 rounded-lg bg-violet-700 hover:bg-violet-600 text-white text-sm font-semibold disabled:opacity-50"
              >
                {examLoading ? <Loader2 className="h-4 w-4 animate-spin inline" /> : null}
                Refresh list
              </button>
            </div>
            {!selectedDoc && (
              <p className="text-sm text-amber-200/90">Select a course above to load exam questions for that PDF.</p>
            )}
            {selectedDoc && (
              <p className="text-xs text-white/40">
                Showing questions for{" "}
                <span className="text-violet-200/90 font-medium">
                  {documents.find((d) => d.id === selectedDoc)?.original_filename ?? "selected course"}
                </span>
              </p>
            )}
            {examError && (
              <div className="rounded-lg border border-rose-400/35 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">{examError}</div>
            )}
            {examLoading && <p className="text-sm text-white/50">Loading questions…</p>}
            {!examLoading && selectedDoc && examQuestions.length === 0 && (
              <p className="text-sm text-white/50">No questions for this filter.</p>
            )}
            <div className="space-y-6 max-h-[70vh] overflow-y-auto pr-1">
              {examQuestions.map((q) => {
                const preview = questionPreview[q.id];
                return (
                  <article key={q.id} className="rounded-xl border border-white/10 p-4 space-y-3" style={{ background: "rgba(8,10,24,0.65)" }}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs px-2 py-0.5 rounded-full border border-white/20 text-white/60">{q.question_type}</span>
                      <span className="text-xs text-white/35">{q.difficulty}</span>
                    </div>
                    <p className="text-sm font-medium text-white/90">{q.stem}</p>
                    {q.question_type === "mcq" && q.options && (
                      <div className="text-xs text-white/50 space-y-1">
                        {Object.entries(q.options).map(([k, v]) => (
                          <div key={k}>
                            <span className="text-violet-300 font-mono">{k}.</span> {v}
                          </div>
                        ))}
                      </div>
                    )}
                    <div>
                      <p className="text-xs text-white/40 mb-1">Stored correct answer</p>
                      <p className="text-sm text-teal-200/90 whitespace-pre-wrap">{q.answer}</p>
                    </div>
                    {q.question_type === "short_answer" && (
                      <label className="block text-xs text-white/55">
                        Acceptable close answers (one per line — used for embedding match)
                        <textarea
                          value={questionAliases[q.id] ?? ""}
                          onChange={(e) =>
                            setQuestionAliases((prev) => ({ ...prev, [q.id]: e.target.value }))
                          }
                          rows={4}
                          className="mt-1 w-full px-3 py-2 rounded-lg bg-black/35 border border-white/15 text-sm text-white/90"
                          placeholder="e.g. stochastic gradient descent&#10;SGD optimizer"
                        />
                      </label>
                    )}
                    <label className="inline-flex items-center gap-2 text-sm text-white/70">
                      <input
                        type="checkbox"
                        checked={questionVerified[q.id] ?? false}
                        onChange={(e) =>
                          setQuestionVerified((prev) => ({ ...prev, [q.id]: e.target.checked }))
                        }
                      />
                      Mark grading config as reviewed / OK for production
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => saveQuestionGrading(q.id)}
                        disabled={questionSubmitting === q.id}
                        className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-semibold disabled:opacity-50"
                      >
                        {questionSubmitting === q.id ? <Loader2 className="h-4 w-4 animate-spin inline" /> : null}
                        Save grading fields
                      </button>
                    </div>
                    <div className="border-t border-white/10 pt-3 space-y-2">
                      <p className="text-xs font-semibold text-white/50 uppercase tracking-wide">Grading evaluation</p>
                      <label className="block text-xs text-white/50">
                        Sample student answer (try a wrong or partial phrasing)
                        <textarea
                          value={sampleAnswers[q.id] ?? ""}
                          onChange={(e) =>
                            setSampleAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))
                          }
                          rows={2}
                          className="mt-1 w-full px-3 py-2 rounded-lg bg-black/35 border border-white/15 text-sm text-white/90"
                        />
                      </label>
                      <button
                        type="button"
                        onClick={() => runGradingPreview(q.id)}
                        disabled={questionPreviewing === q.id}
                        className="px-3 py-1.5 rounded-lg bg-teal-700 hover:bg-teal-600 text-white text-sm font-semibold disabled:opacity-50"
                      >
                        {questionPreviewing === q.id ? <Loader2 className="h-4 w-4 animate-spin inline" /> : null}
                        Run grading check
                      </button>
                      {preview && (
                        <div className="rounded-lg border border-teal-500/30 bg-teal-950/20 p-3 text-xs space-y-2 text-white/75">
                          <p>
                            {preview.grading_model_version && (
                              <>
                                <span className="text-white/50">Model:</span>{" "}
                                <span className="text-violet-200 font-mono">{preview.grading_model_version}</span>
                                {" · "}
                              </>
                            )}
                            <span className="text-white/50">Combined similarity:</span>{" "}
                            <span className="text-teal-300 font-mono">
                              {preview.best_combined_similarity ?? preview.best_cosine_similarity}
                            </span>
                            {" · "}
                            <span className="text-white/50">Cosine:</span>{" "}
                            <span className="text-teal-300/80 font-mono">{preview.best_cosine_similarity}</span>
                            {preview.best_cross_encoder_similarity != null && (
                              <>
                                {" · "}
                                <span className="text-white/50">Cross-encoder:</span>{" "}
                                <span className="text-teal-300/80 font-mono">{preview.best_cross_encoder_similarity}</span>
                              </>
                            )}
                            {" · "}
                            <span className="text-white/50">Points:</span>{" "}
                            <span className="text-teal-300 font-mono">{preview.points_if_graded_now}</span>
                          </p>
                          {preview.per_reference.length > 0 && (
                            <ul className="space-y-1 list-disc list-inside text-white/60">
                              {preview.per_reference.map((row, i) => (
                                <li key={i}>
                                  <span className="text-violet-300">{row.role}</span>: cos {row.cosine_similarity}
                                  {row.cross_encoder_similarity != null && (
                                    <> · ce {row.cross_encoder_similarity}</>
                                  )}{" "}
                                  <span className="text-white/35">— {row.reference_excerpt.slice(0, 120)}
                                    {row.reference_excerpt.length > 120 ? "…" : ""}</span>
                                </li>
                              ))}
                            </ul>
                          )}
                          <ul className="space-y-0.5 text-amber-100/90">
                            {preview.notes.map((n, i) => (
                              <li key={i}>{n}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          </section>
        )}
      </main>
  );
}

const FIGURE_HEALTH_STYLES: Record<string, string> = {
  ok: "bg-emerald-500/20 text-emerald-200 border-emerald-400/30",
  processing: "bg-blue-500/20 text-blue-200 border-blue-400/30",
  ready_no_figures: "bg-amber-500/20 text-amber-200 border-amber-400/30",
  ingestion_error: "bg-rose-500/20 text-rose-200 border-rose-400/30",
  missing_files: "bg-orange-500/20 text-orange-200 border-orange-400/30",
  missing_path: "bg-orange-500/20 text-orange-200 border-orange-400/30",
  no_ocr: "bg-orange-500/20 text-orange-200 border-orange-400/30",
  unknown: "bg-white/10 text-white/60 border-white/20",
};

function PipelineBadge({
  label,
  ok,
  detail,
}: {
  label: string;
  ok: boolean;
  detail?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11px] font-semibold border ${
        ok
          ? "bg-emerald-500/15 text-emerald-200 border-emerald-400/35"
          : "bg-rose-500/15 text-rose-200 border-rose-400/35"
      }`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${ok ? "bg-emerald-400" : "bg-rose-400"}`} />
      {label}
      {detail ? <span className="font-normal opacity-75">({detail})</span> : null}
    </span>
  );
}

function FigureHealthBadge({ health }: { health: string }) {
  const style = FIGURE_HEALTH_STYLES[health] ?? FIGURE_HEALTH_STYLES.unknown;
  return (
    <span className={`inline-block px-2 py-0.5 rounded-md text-[10px] font-semibold uppercase tracking-wide border ${style}`}>
      {health.replace(/_/g, " ")}
    </span>
  );
}

function MetricTile({ label, value }: { label: string; value: number | string }) {
  return (
    <div className={`rounded-xl p-4 ${studyPanelClass()}`}>
      <p className="text-xs uppercase tracking-wide text-study-cream-muted">{label}</p>
      <p className="mt-1 text-2xl font-bold text-study-cream flex items-center gap-2 font-study-display">
        <Target className="h-4 w-4 text-study-sage" />
        {value}
      </p>
    </div>
  );
}

function ChartPanel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className={`rounded-2xl p-4 ${studyPanelClass()}`}>
      <h3 className="text-sm font-semibold text-study-cream mb-2 font-study-display">{title}</h3>
      {children}
    </div>
  );
}
