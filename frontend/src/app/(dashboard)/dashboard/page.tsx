"use client";

import { useEffect, useState, type ElementType } from "react";
import { useRouter } from "next/navigation";
import {
  BarChart3,
  BookOpen,
  ClipboardList,
  FileText,
  Layers,
  Loader2,
  Network,
  Search,
  Trophy,
  Upload,
} from "lucide-react";
import {
  LearningPageHeader,
  learningMainClass,
  learningPanelClass,
  studyPrimaryButtonClass,
} from "@/components/learning-shell";
import { documentsApi, studyApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import { DocumentOut, FlashcardListResponse, SummaryListResponse } from "@/types";

function StatusPill({ status }: { status: DocumentOut["status"] }) {
  const cfg: Record<string, string> = {
    ready: "bg-teal-500/15 text-teal-300 border border-teal-500/30",
    processing: "bg-study-plum/15 text-study-plum border border-study-plum/30",
    pending: "bg-white/5 text-study-cream-muted border border-white/15",
    error: "bg-red-500/10 text-red-300 border border-red-500/25",
  };
  return (
    <span className={cn("text-xs font-medium px-2.5 py-0.5 rounded-full capitalize", cfg[status] ?? cfg.pending)}>
      {status}
    </span>
  );
}

function StatBox({ label, value, loading }: { label: string; value: number; loading: boolean }) {
  return (
    <div className={cn("px-4 py-4 sm:py-5", learningPanelClass())}>
      <p className="text-xs font-semibold uppercase tracking-wider text-study-cream-muted">{label}</p>
      {loading ? (
        <div className="mt-2 h-8 w-16 rounded bg-white/10 animate-pulse" />
      ) : (
        <p className="mt-1 text-2xl sm:text-3xl font-study-display font-bold text-study-sage tabular-nums">{value}</p>
      )}
    </div>
  );
}

function ToolCard({
  title,
  description,
  href,
  icon: Icon,
}: {
  title: string;
  description: string;
  href: string;
  icon: ElementType;
}) {
  const router = useRouter();
  return (
    <button
      type="button"
      onClick={() => router.push(href)}
      className={cn(
        "w-full text-left p-5 sm:p-6 transition-all hover:border-teal-400/35 hover:shadow-lg hover:shadow-teal-500/10",
        learningPanelClass(),
      )}
    >
      <div className="flex items-start gap-4">
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-study-sage-dim text-study-sage border border-study-sage/25">
          <Icon className="h-5 w-5" strokeWidth={2} />
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="font-study-display text-lg font-semibold text-study-cream">{title}</h3>
          <p className="mt-1 text-sm text-study-cream-muted leading-relaxed">{description}</p>
        </div>
        <span className="text-sm font-semibold text-teal-300 shrink-0 hidden sm:inline">Open →</span>
      </div>
    </button>
  );
}

const STUDY_TOOLS: { title: string; description: string; href: string; icon: ElementType }[] = [
  { title: "Summaries", description: "Chapter overviews generated from your PDFs.", href: "/summary", icon: FileText },
  { title: "Flashcards", description: "Spaced recall drills tied to each document.", href: "/flashcards", icon: Layers },
  { title: "Question bank", description: "MCQ and short-answer items for practice.", href: "/questions", icon: BookOpen },
  { title: "Library search", description: "Semantic search across all uploaded material.", href: "/search", icon: Search },
  { title: "Concept map", description: "See how ideas connect across your library.", href: "/concepts", icon: Network },
];

export default function DashboardPage() {
  const router = useRouter();
  const [pageLoading, setPageLoading] = useState(true);
  const [statsLoading, setStatsLoading] = useState(true);
  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [stats, setStats] = useState({ documents: 0, flashcards: 0, summaries: 0 });

  useEffect(() => {
    async function load() {
      try {
        const docsRes = await documentsApi.list();
        const docs = docsRes.data as DocumentOut[];
        setDocuments(docs);
        const readyDocs = docs.filter((d) => d.status === "ready");
        let totalFlashcards = 0;
        let totalSummaries = 0;
        await Promise.all(
          readyDocs.map(async (doc) => {
            try {
              const [fcRes, sumRes] = await Promise.all([
                studyApi.flashcards(doc.id),
                studyApi.summaries(doc.id),
              ]);
              totalFlashcards += (fcRes.data as FlashcardListResponse).total;
              totalSummaries += (sumRes.data as SummaryListResponse).total;
            } catch {
              /* ignore */
            }
          }),
        );
        setStats({ documents: readyDocs.length, flashcards: totalFlashcards, summaries: totalSummaries });
      } catch {
        /* ignore */
      } finally {
        setStatsLoading(false);
        setPageLoading(false);
      }
    }
    load();
  }, []);

  if (pageLoading) {
    return (
      <main className={cn(learningMainClass, "flex items-center justify-center min-h-[50vh]")}>
        <Loader2 className="h-8 w-8 animate-spin text-study-sage" />
      </main>
    );
  }

  const recent = documents.slice(0, 8);

  return (
    <main className={learningMainClass}>
      <LearningPageHeader
        title="Your learning workspace"
        description="Upload course PDFs, then study with summaries, flashcards, and exams — all organized in one place."
        actions={
          <button type="button" onClick={() => router.push("/upload")} className={studyPrimaryButtonClass()}>
            <Upload className="h-4 w-4" />
            Upload PDF
          </button>
        }
      />

      <section className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4 mb-8 lg:mb-10" aria-label="Workspace statistics">
        <StatBox label="Ready PDFs" value={stats.documents} loading={statsLoading} />
        <StatBox label="Flashcards" value={stats.flashcards} loading={statsLoading} />
        <StatBox label="Summaries" value={stats.summaries} loading={statsLoading} />
        <StatBox label="Total uploads" value={documents.length} loading={statsLoading} />
      </section>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 lg:gap-8">
        <div className="xl:col-span-8 space-y-8">
          <section>
            <h2 className="text-sm font-bold uppercase tracking-wider text-study-cream-muted mb-4">Primary activities</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <ToolCard
                title="Exams"
                description="Timed assessments with scoring and concept breakdowns."
                href="/exams"
                icon={ClipboardList}
              />
              <ToolCard
                title="My documents"
                description="Manage uploads, ingestion status, and repositories."
                href="/upload"
                icon={Upload}
              />
            </div>
          </section>

          <section>
            <h2 className="text-sm font-bold uppercase tracking-wider text-study-cream-muted mb-4">Study tools</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {STUDY_TOOLS.map((tool) => (
                <ToolCard key={tool.href} {...tool} />
              ))}
            </div>
          </section>

          <section>
            <h2 className="text-sm font-bold uppercase tracking-wider text-study-cream-muted mb-4">Progress</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <ToolCard
                title="Performance"
                description="Track accuracy and difficulty over time."
                href="/performance"
                icon={BarChart3}
              />
              <ToolCard
                title="Leaderboards"
                description="Compare progress on canonical topics."
                href="/leaderboards"
                icon={Trophy}
              />
            </div>
          </section>
        </div>

        <aside className="xl:col-span-4">
          <section className={cn("overflow-hidden", learningPanelClass())}>
            <div className="flex items-center justify-between gap-3 border-b border-study-border px-4 py-3 sm:px-5">
              <h2 className="font-study-display text-lg font-semibold text-study-cream">Recent documents</h2>
              <button
                type="button"
                onClick={() => router.push("/upload")}
                className="text-sm font-semibold text-teal-300 hover:text-teal-200"
              >
                View all
              </button>
            </div>
            {recent.length === 0 ? (
              <p className="px-5 py-12 text-center text-sm text-study-cream-muted">
                No PDFs yet. Upload a syllabus or lecture notes to get started.
              </p>
            ) : (
              <ul className="divide-y divide-study-border/80">
                {recent.map((doc) => (
                  <li key={doc.id}>
                    <button
                      type="button"
                      onClick={() => router.push("/upload")}
                      className="w-full text-left px-4 py-3.5 sm:px-5 hover:bg-study-paper transition-colors flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-study-cream truncate">{doc.original_filename}</p>
                        <p className="text-xs text-study-cream-muted mt-0.5">{doc.page_count} pages</p>
                      </div>
                      <StatusPill status={doc.status} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </aside>
      </div>
    </main>
  );
}
