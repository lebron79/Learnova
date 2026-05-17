"use client";

import { LearningPageHeader, learningMainClass } from "@/components/learning-shell";
import { cn } from "@/lib/utils";
import { useEffect, useMemo, useState, type ComponentType, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import Cookies from "js-cookie";
import {
  ArrowLeft,
  BarChart3,
  BookMarked,
  BrainCircuit,
  ClipboardList,
  GraduationCap,
  LayoutDashboard,
  Loader2,
  PieChart as PieChartIcon,
  ShieldCheck,
  Target,
  TriangleAlert,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { performanceApi } from "@/lib/api";
import { ActivityStats, PerformanceConceptScore, StudentPerformanceOverview } from "@/types";

/* Power BI–inspired categorical palette on dark UI */
const PALETTE = {
  teal: "#2dd4bf",
  indigo: "#818cf8",
  violet: "#a78bfa",
  amber: "#fbbf24",
  rose: "#fb7185",
  sky: "#38bdf8",
  muted: "rgba(255,255,255,0.35)",
  grid: "rgba(255,255,255,0.08)",
};

const CONTENT_COLORS = [PALETTE.indigo, PALETTE.teal, PALETTE.violet, PALETTE.amber];
const PIE_COLORS = [PALETTE.teal, PALETTE.indigo, PALETTE.muted];

type TooltipRow = { name?: string; value?: number | string };

function ChartTooltipBody({
  active,
  payload,
  label,
  formatValue,
  subtitle,
}: {
  active?: boolean;
  payload?: readonly TooltipRow[];
  label?: string | number;
  formatValue?: (v: number) => string;
  subtitle?: string;
}) {
  if (!active || !payload?.length) return null;
  const row = payload[0];
  const v = Number(row.value ?? 0);
  const title = String(row.name ?? label ?? "");
  const text = formatValue ? formatValue(v) : String(v);
  return (
    <div
      className="rounded-lg border border-white/15 px-3 py-2 text-xs shadow-xl backdrop-blur-sm"
      style={{ background: "rgba(14,14,32,0.96)" }}
    >
      {title && <p className="font-medium text-white/90 mb-0.5">{title}</p>}
      {subtitle && <p className="text-white/45 text-[10px] mb-0.5">{subtitle}</p>}
      <p className="text-white/70 tabular-nums">{text}</p>
    </div>
  );
}

function ChartCard({
  icon: Icon,
  title,
  description,
  children,
  className = "",
}: {
  icon: ComponentType<{ className?: string }>;
  title: string;
  description: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`rounded-2xl border border-white/10 p-4 sm:p-5 flex flex-col ${className}`}
      style={{ background: "rgba(255,255,255,0.035)" }}
    >
      <div className="flex items-start gap-3 mb-1">
        <div className="rounded-lg p-2 shrink-0" style={{ background: "rgba(99,102,241,0.12)" }}>
          <Icon className="w-4 h-4 text-indigo-300" />
        </div>
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-white tracking-tight">{title}</h2>
          <p className="text-[11px] sm:text-xs text-white/45 mt-1 leading-relaxed">{description}</p>
        </div>
      </div>
      <div className="flex-1 min-h-[200px] mt-3">{children}</div>
    </div>
  );
}

function buildActivityCharts(a: ActivityStats) {
  const generated = [
    { name: "Flashcards", value: a.flashcards_created, fill: CONTENT_COLORS[0] },
    { name: "Summaries", value: a.summaries_generated, fill: CONTENT_COLORS[1] },
    { name: "Questions", value: a.questions_generated, fill: CONTENT_COLORS[2] },
    { name: "Exams (created)", value: a.exams_created, fill: CONTENT_COLORS[3] },
  ];
  const engagement = [
    { name: "Flashcards read", value: a.flashcards_read, fill: PALETTE.sky },
    { name: "Exams taken", value: a.exams_taken, fill: PALETTE.rose },
  ];
  const examScores = [
    { name: "Average", value: Math.round(a.avg_exam_score * 10) / 10, fill: PALETTE.indigo },
    { name: "Best", value: Math.round(a.best_exam_score * 10) / 10, fill: PALETTE.teal },
  ];
  const notReady = Math.max(0, a.courses_uploaded - a.courses_ready);
  const pipeline =
    a.courses_uploaded === 0
      ? []
      : [
          { name: "Ready to study", value: a.courses_ready, fill: PIE_COLORS[0] },
          ...(notReady > 0 ? [{ name: "Still processing", value: notReady, fill: PIE_COLORS[1] }] : []),
        ];
  return { generated, engagement, examScores, pipeline, notReady };
}

function conceptBarData(items: PerformanceConceptScore[]) {
  return items.map((item) => ({
    name:
      item.concept_name.length > 28
        ? `${item.concept_name.slice(0, 26)}…`
        : item.concept_name,
    fullName: item.concept_name,
    percentage: item.percentage,
    score: item.score,
    total: item.total,
  }));
}

export default function PerformancePage() {
  const router = useRouter();
  const [data, setData] = useState<StudentPerformanceOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!Cookies.get("access_token")) {
      router.push("/login");
      return;
    }
    performanceApi
      .overview()
      .then((res) => setData(res.data))
      .catch(() => setError("Failed to load performance data."))
      .finally(() => setLoading(false));
  }, [router]);

  const charts = useMemo(() => (data ? buildActivityCharts(data.activity) : null), [data]);

  const hasAnyActivity =
    data &&
    (data.activity.courses_uploaded > 0 ||
      data.activity.flashcards_created > 0 ||
      data.activity.exams_taken > 0 ||
      data.activity.summaries_generated > 0);

  return (
    <main className={cn(learningMainClass, "space-y-8")}>
      <LearningPageHeader
        title="Performance"
        description="Track study activity, document processing, and concept mastery over time."
      />

        {loading && (
          <div className="flex items-center gap-2 text-white/50">
            <Loader2 className="w-4 h-4 animate-spin" /> Loading analytics…
          </div>
        )}
        {error && (
          <div
            className="rounded-xl border border-red-500/30 px-4 py-3 text-sm text-red-200"
            style={{ background: "rgba(239,68,68,0.08)" }}
          >
            {error}
          </div>
        )}

        {!loading && data && charts && (
          <>
            {/* KPI strip — numeric highlights with short captions */}
            <section
              className="grid grid-cols-2 sm:grid-cols-4 gap-3"
              aria-label="Key performance indicators"
            >
              <div className="rounded-xl border border-white/10 p-4" style={{ background: "rgba(255,255,255,0.04)" }}>
                <p className="text-[10px] uppercase tracking-wider text-white/35 font-medium">Courses</p>
                <p className="text-2xl font-bold text-white tabular-nums mt-1">{data.activity.courses_ready}</p>
                <p className="text-[11px] text-white/40 mt-1">Ready of {data.activity.courses_uploaded} uploaded</p>
              </div>
              <div className="rounded-xl border border-white/10 p-4" style={{ background: "rgba(255,255,255,0.04)" }}>
                <p className="text-[10px] uppercase tracking-wider text-white/35 font-medium">Study items</p>
                <p className="text-2xl font-bold text-white tabular-nums mt-1">
                  {data.activity.flashcards_created + data.activity.questions_generated}
                </p>
                <p className="text-[11px] text-white/40 mt-1">Flashcards + questions generated</p>
              </div>
              <div className="rounded-xl border border-white/10 p-4" style={{ background: "rgba(255,255,255,0.04)" }}>
                <p className="text-[10px] uppercase tracking-wider text-white/35 font-medium">Practice</p>
                <p className="text-2xl font-bold text-white tabular-nums mt-1">{data.activity.exams_taken}</p>
                <p className="text-[11px] text-white/40 mt-1">Graded exam attempts recorded</p>
              </div>
              <div className="rounded-xl border border-white/10 p-4" style={{ background: "rgba(255,255,255,0.04)" }}>
                <p className="text-[10px] uppercase tracking-wider text-white/35 font-medium">Exam scores</p>
                <p className="text-2xl font-bold text-teal-300 tabular-nums mt-1">{data.activity.avg_exam_score}%</p>
                <p className="text-[11px] text-white/40 mt-1">Average · best {data.activity.best_exam_score}%</p>
              </div>
            </section>

            <div className="grid lg:grid-cols-2 gap-4">
              <ChartCard
                icon={BarChart3}
                title="Content you generated"
                description="Counts of materials the platform created from your PDFs. Higher bars mean more automated study assets; balance generation with review (flashcards read / exams taken)."
              >
                {!hasAnyActivity ? (
                  <p className="text-sm text-white/40 flex items-center h-full justify-center">Upload a course to see this chart fill in.</p>
                ) : (
                  <ResponsiveContainer width="100%" height={240}>
                    <BarChart data={charts.generated} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke={PALETTE.grid} vertical={false} />
                      <XAxis dataKey="name" tick={{ fill: PALETTE.muted, fontSize: 11 }} axisLine={{ stroke: PALETTE.grid }} />
                      <YAxis tick={{ fill: PALETTE.muted, fontSize: 11 }} axisLine={false} allowDecimals={false} />
                      <Tooltip
                        content={({ active, payload, label }) => (
                          <ChartTooltipBody
                            active={active}
                            payload={payload as readonly TooltipRow[] | undefined}
                            label={label}
                            formatValue={(v) => `${v} items`}
                            subtitle="Generated count"
                          />
                        )}
                      />
                      <Bar dataKey="value" radius={[6, 6, 0, 0]} name="Count">
                        {charts.generated.map((entry, i) => (
                          <Cell key={entry.name} fill={entry.fill ?? CONTENT_COLORS[i % CONTENT_COLORS.length]} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </ChartCard>

              <ChartCard
                icon={TrendingUp}
                title="Engagement"
                description="How much you actually use what was generated—flashcards opened and exams attempted. Aim to bring these closer to your creation counts over time."
              >
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={charts.engagement} layout="vertical" margin={{ top: 8, right: 24, left: 8, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={PALETTE.grid} horizontal={false} />
                    <XAxis type="number" tick={{ fill: PALETTE.muted, fontSize: 11 }} axisLine={{ stroke: PALETTE.grid }} />
                    <YAxis type="category" dataKey="name" width={108} tick={{ fill: PALETTE.muted, fontSize: 11 }} axisLine={false} />
                    <Tooltip
                      content={({ active, payload, label }) => (
                        <ChartTooltipBody
                          active={active}
                          payload={payload as readonly TooltipRow[] | undefined}
                          label={label}
                          formatValue={(v) => `${v} times`}
                          subtitle="Engagement"
                        />
                      )}
                    />
                    <Bar dataKey="value" radius={[0, 6, 6, 0]} name="Count">
                      {charts.engagement.map((entry) => (
                        <Cell key={entry.name} fill={entry.fill} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </ChartCard>
            </div>

            <div className="grid lg:grid-cols-2 gap-4">
              <ChartCard
                icon={PieChartIcon}
                title="Course pipeline"
                description="Share of uploaded documents that finished processing and are ready for concepts, flashcards, and exams. Pending files are still parsing or embedding."
              >
                <div className="flex flex-col sm:flex-row items-center gap-4 h-full min-h-[220px]">
                  {charts.pipeline.length === 0 ? (
                    <p className="text-sm text-white/40 w-full text-center py-12">
                      No documents uploaded yet. The donut chart will show ready vs processing once you add PDFs.
                    </p>
                  ) : (
                    <>
                      <div className="w-full sm:w-1/2 h-[200px]">
                        <ResponsiveContainer width="100%" height="100%">
                          <PieChart>
                            <Pie
                              data={charts.pipeline}
                              dataKey="value"
                              nameKey="name"
                              cx="50%"
                              cy="50%"
                              innerRadius={52}
                              outerRadius={78}
                              paddingAngle={2}
                              stroke="rgba(0,0,0,0.2)"
                            >
                              {charts.pipeline.map((entry, i) => (
                                <Cell key={entry.name} fill={entry.fill ?? PIE_COLORS[i % PIE_COLORS.length]} />
                              ))}
                            </Pie>
                            <Tooltip
                              content={({ active, payload, label }) => (
                                <ChartTooltipBody
                                  active={active}
                                  payload={payload as readonly TooltipRow[] | undefined}
                                  label={label}
                                  formatValue={(v) => `${v} course(s)`}
                                  subtitle="Pipeline"
                                />
                              )}
                            />
                          </PieChart>
                        </ResponsiveContainer>
                      </div>
                      <ul className="text-xs text-white/55 space-y-2 sm:flex-1 w-full">
                        <li className="flex items-center gap-2">
                          <span className="w-2 h-2 rounded-full shrink-0" style={{ background: PIE_COLORS[0] }} />
                          <span>
                            <span className="text-white/80 font-medium">{data.activity.courses_ready}</span> ready —
                            full study workflow available.
                          </span>
                        </li>
                        {charts.notReady > 0 && (
                          <li className="flex items-center gap-2">
                            <span className="w-2 h-2 rounded-full shrink-0" style={{ background: PIE_COLORS[1] }} />
                            <span>
                              <span className="text-white/80 font-medium">{charts.notReady}</span> still processing or
                              not yet ready.
                            </span>
                          </li>
                        )}
                        <li className="text-white/35 pt-1">Total uploaded: {data.activity.courses_uploaded}</li>
                      </ul>
                    </>
                  )}
                </div>
              </ChartCard>

              <ChartCard
                icon={Target}
                title="Exam outcomes"
                description="Your mean score across graded attempts versus your personal best. A large gap suggests inconsistent preparation; a narrow gap means steady performance."
              >
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={charts.examScores} margin={{ top: 16, right: 12, left: 4, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={PALETTE.grid} vertical={false} />
                    <XAxis dataKey="name" tick={{ fill: PALETTE.muted, fontSize: 12 }} axisLine={{ stroke: PALETTE.grid }} />
                    <YAxis
                      domain={[0, 100]}
                      tick={{ fill: PALETTE.muted, fontSize: 11 }}
                      axisLine={false}
                      tickFormatter={(v) => `${v}%`}
                    />
                    <Tooltip
                      content={({ active, payload, label }) => (
                        <ChartTooltipBody
                          active={active}
                          payload={payload as readonly TooltipRow[] | undefined}
                          label={label}
                          formatValue={(v) => `${v}%`}
                          subtitle="Exam score"
                        />
                      )}
                    />
                    <Bar dataKey="value" radius={[6, 6, 0, 0]} name="%">
                      {charts.examScores.map((entry) => (
                        <Cell key={entry.name} fill={entry.fill} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
                <p className="text-[11px] text-white/35 mt-2 text-center">Percentages from auto-graded attempts only.</p>
              </ChartCard>
            </div>

            <section className="grid md:grid-cols-2 gap-4">
              <ChartCard
                icon={ShieldCheck}
                title="Strengths (by concept)"
                description="Top concepts where your graded answers scored highest—use these as anchors when linking new material."
              >
                {data.strengths.length === 0 ? (
                  <p className="text-sm text-white/40 flex items-center justify-center h-40">
                    Not enough graded data yet. Complete a few exams to populate this chart.
                  </p>
                ) : (
                  <ResponsiveContainer width="100%" height={Math.max(180, data.strengths.length * 44)}>
                    <BarChart
                      layout="vertical"
                      data={conceptBarData(data.strengths)}
                      margin={{ top: 4, right: 16, left: 4, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke={PALETTE.grid} horizontal={false} />
                      <XAxis type="number" domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fill: PALETTE.muted, fontSize: 10 }} />
                      <YAxis type="category" dataKey="name" width={100} tick={{ fill: PALETTE.muted, fontSize: 10 }} axisLine={false} />
                      <Tooltip
                        content={({ active, payload }) => {
                          if (!active || !payload?.[0]) return null;
                          const p = payload[0].payload as {
                            fullName: string;
                            percentage: number;
                            score: number;
                            total: number;
                          };
                          return (
                            <div
                              className="rounded-lg border border-teal-500/25 px-3 py-2 text-xs"
                              style={{ background: "rgba(14,14,32,0.96)" }}
                            >
                              <p className="font-medium text-teal-200/95">{p.fullName}</p>
                              <p className="text-white/65 mt-1">
                                {p.percentage}% correct ({p.score}/{p.total})
                              </p>
                            </div>
                          );
                        }}
                      />
                      <Bar dataKey="percentage" fill={PALETTE.teal} radius={[0, 4, 4, 0]} name="%" />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </ChartCard>

              <ChartCard
                icon={TriangleAlert}
                title="Focus areas (by concept)"
                description="Concepts with the lowest success rate on graded items—prioritize flashcards and short quizzes here before large exams."
              >
                {data.weaknesses.length === 0 ? (
                  <p className="text-sm text-white/40 flex items-center justify-center h-40">
                    No weak spots detected yet, or not enough attempts to compare.
                  </p>
                ) : (
                  <ResponsiveContainer width="100%" height={Math.max(180, data.weaknesses.length * 44)}>
                    <BarChart
                      layout="vertical"
                      data={conceptBarData(data.weaknesses)}
                      margin={{ top: 4, right: 16, left: 4, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke={PALETTE.grid} horizontal={false} />
                      <XAxis type="number" domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fill: PALETTE.muted, fontSize: 10 }} />
                      <YAxis type="category" dataKey="name" width={100} tick={{ fill: PALETTE.muted, fontSize: 10 }} axisLine={false} />
                      <Tooltip
                        content={({ active, payload }) => {
                          if (!active || !payload?.[0]) return null;
                          const p = payload[0].payload as {
                            fullName: string;
                            percentage: number;
                            score: number;
                            total: number;
                          };
                          return (
                            <div
                              className="rounded-lg border border-rose-500/25 px-3 py-2 text-xs"
                              style={{ background: "rgba(14,14,32,0.96)" }}
                            >
                              <p className="font-medium text-rose-200/95">{p.fullName}</p>
                              <p className="text-white/65 mt-1">
                                {p.percentage}% correct ({p.score}/{p.total})
                              </p>
                            </div>
                          );
                        }}
                      />
                      <Bar dataKey="percentage" fill={PALETTE.rose} radius={[0, 4, 4, 0]} name="%" />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </ChartCard>
            </section>

            <section
              className="rounded-2xl border border-indigo-500/25 p-5 sm:p-6 space-y-4"
              style={{ background: "linear-gradient(135deg, rgba(99,102,241,0.1) 0%, rgba(15,15,35,0.5) 100%)" }}
            >
              <div className="flex items-start gap-3">
                <div className="rounded-lg p-2 shrink-0" style={{ background: "rgba(99,102,241,0.2)" }}>
                  <BookMarked className="w-5 h-5 text-indigo-200" />
                </div>
                <div>
                  <h2 className="text-white font-semibold flex items-center gap-2 text-base">
                    <LayoutDashboard className="w-4 h-4 text-indigo-300 opacity-80" />
                    Narrative summary &amp; next steps
                  </h2>
                  <p className="text-[11px] text-white/40 mt-1 max-w-2xl">
                    Plain-language interpretation of the metrics above—like the text panel next to visuals in Power BI.
                  </p>
                </div>
              </div>
              <p className="text-white/85 text-sm leading-relaxed border-l-2 border-indigo-400/40 pl-4">{data.summary}</p>
              <div>
                <p className="text-xs font-medium text-white/50 uppercase tracking-wide mb-2 flex items-center gap-1.5">
                  <ClipboardList className="w-3.5 h-3.5" />
                  Recommendations
                </p>
                <ul className="space-y-2 text-sm text-white/75">
                  {data.recommendations.map((r, idx) => (
                    <li key={idx} className="flex gap-2">
                      <GraduationCap className="w-4 h-4 text-amber-400/80 shrink-0 mt-0.5" />
                      <span>{r}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </section>
          </>
        )}
    </main>
  );
}
