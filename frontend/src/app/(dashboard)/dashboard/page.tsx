"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Cookies from "js-cookie";
import {
  BookOpen,
  BrainCircuit,
  ChevronRight,
  ClipboardList,
  Clock,
  FileText,
  GitBranch,
  Layers,
  Loader2,
  LogOut,
  Search,
  Sparkles,
  GraduationCap,
  Upload,
  User as UserIcon,
  Zap,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { authApi, documentsApi, studyApi } from "@/lib/api";
import { AnimatedBackground } from "@/components/animated-background";
import {
  DocumentOut,
  FlashcardListResponse,
  SummaryListResponse,
  User,
} from "@/types";

// ── Tool cards config ──────────────────────────────────────────────────────────

// Palette: indigo · violet · teal
const PALETTE = [
  { glow: "hover:shadow-indigo-500/20", border: "hover:border-indigo-500/40", iconGrad: "from-indigo-500 to-indigo-400" },
  { glow: "hover:shadow-violet-500/20", border: "hover:border-violet-500/40", iconGrad: "from-violet-500 to-violet-400" },
  { glow: "hover:shadow-teal-500/20",   border: "hover:border-teal-500/40",   iconGrad: "from-teal-500 to-teal-400"   },
];

const TOOLS = [
  { label: "Search Content",   desc: "Semantic search across all your documents",         icon: Search,      href: "/search",    ...PALETTE[0] },
  { label: "Knowledge Graph",  desc: "Explore concept relationships visually",            icon: GitBranch,   href: "/concepts",  ...PALETTE[1] },
  { label: "Flashcards",       desc: "Review key concepts with interactive flip cards",   icon: Layers,      href: "/flashcards",...PALETTE[2] },
  { label: "Summaries",        desc: "AI-generated chapter-by-chapter summaries",         icon: FileText,    href: "/summary",   ...PALETTE[0] },
  { label: "Question Bank",    desc: "Test yourself with generated exam questions",        icon: ClipboardList,href: "/questions", ...PALETTE[1] },
  { label: "Exam Engine",      desc: "Take timed AI-generated exams with instant scoring",  icon: GraduationCap,href: "/exams",     ...PALETTE[0] },
  { label: "Upload Course",    desc: "Add a new PDF document to your library",            icon: Upload,      href: "/upload",    ...PALETTE[2] },
];

// ── Subcomponents ──────────────────────────────────────────────────────────────

function StatusPill({ status }: { status: DocumentOut["status"] }) {
  const cfg: Record<string, string> = {
    ready: "bg-teal-500/20 text-teal-300 border border-teal-500/30",
    processing: "bg-indigo-500/20 text-indigo-300 border border-indigo-500/30",
    pending: "bg-violet-500/20 text-violet-300 border border-violet-500/30",
    error: "bg-white/10 text-white/50 border border-white/20",
  };
  return (
    <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${cfg[status] ?? cfg.pending}`}>
      {status}
    </span>
  );
}

interface StatCardProps {
  label: string;
  value: number;
  icon: React.ElementType;
  grad: string;
  shadowColor: string;
  href: string;
  loading: boolean;
}

function StatCard({ label, value, icon: Icon, grad, shadowColor, href, loading }: StatCardProps) {
  const router = useRouter();
  return (
    <button
      className="text-left w-full group"
      onClick={() => router.push(href)}
    >
      <div
        className={`relative overflow-hidden rounded-2xl border border-white/10 backdrop-blur-xl p-6 transition-all duration-300 hover:-translate-y-1 hover:shadow-2xl ${shadowColor}`}
        style={{ background: "rgba(255,255,255,0.05)" }}
      >
        {/* glow orb */}
        <div className={`absolute -top-6 -right-6 h-24 w-24 rounded-full bg-gradient-to-br ${grad} opacity-20 blur-2xl group-hover:opacity-40 transition-opacity`} />
        <div className="relative z-10 flex items-center gap-4">
          <div className={`h-12 w-12 rounded-xl bg-gradient-to-br ${grad} flex items-center justify-center shrink-0 shadow-lg`}>
            <Icon className="h-6 w-6 text-white" />
          </div>
          <div>
            <p className="text-sm text-white/50 font-medium">{label}</p>
            {loading ? (
              <div className="h-9 w-12 bg-white/10 animate-pulse rounded mt-1" />
            ) : (
              <p className={`text-4xl font-bold tracking-tight bg-gradient-to-r ${grad} bg-clip-text text-transparent`}>
                {value}
              </p>
            )}
          </div>
        </div>
      </div>
    </button>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function DashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [pageLoading, setPageLoading] = useState(true);
  const [statsLoading, setStatsLoading] = useState(true);
  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [stats, setStats] = useState({ documents: 0, flashcards: 0, summaries: 0 });

  // Auth check
  useEffect(() => {
    authApi
      .me()
      .then((res) => setUser(res.data))
      .catch(() => router.push("/login"))
      .finally(() => setPageLoading(false));
  }, [router]);

  // Fetch real stats
  useEffect(() => {
    async function fetchStats() {
      try {
        const docsRes = await documentsApi.list();
        const docs = docsRes.data as DocumentOut[];
        setDocuments(docs.slice(0, 6));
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
            } catch { /* ignore */ }
          })
        );
        setStats({ documents: readyDocs.length, flashcards: totalFlashcards, summaries: totalSummaries });
      } catch { /* ignore */ }
      finally { setStatsLoading(false); }
    }
    fetchStats();
  }, []);

  function handleLogout() {
    Cookies.remove("access_token");
    Cookies.remove("refresh_token");
    router.push("/login");
  }

  if (pageLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center" style={{ background: "#0a0a18" }}>
        <Loader2 className="h-8 w-8 animate-spin text-indigo-400" />
      </div>
    );
  }

  const firstName = user?.full_name?.split(" ")[0] ?? user?.username;
  const avatarUrl = user?.avatar_url;

  return (
    <div className="min-h-screen relative" style={{ background: "#0a0a18" }}>
      {/* ── Animated background (shared with login) ── */}
      <AnimatedBackground />

      {/* ── Gradient mesh blobs — dashboard palette ── */}
      <div className="pointer-events-none fixed inset-0 z-[1] overflow-hidden">
        <div className="absolute top-[-20%] right-[-10%] h-[600px] w-[600px] rounded-full bg-teal-600/15 blur-[140px]" />
        <div className="absolute bottom-[-15%] left-[-8%] h-[500px] w-[500px] rounded-full bg-indigo-600/15 blur-[140px]" />
        <div className="absolute top-[40%] left-[45%] h-[400px] w-[400px] rounded-full bg-violet-600/10 blur-[100px]" />
      </div>

      {/* ── Subtle dot-grid overlay ── */}
      <div
        className="pointer-events-none fixed inset-0 z-[1]"
        style={{
          backgroundImage: "radial-gradient(rgba(255,255,255,0.04) 1px, transparent 1px)",
          backgroundSize: "40px 40px",
        }}
      />

      {/* ── Header ── */}
      <header
        className="sticky top-0 z-30 border-b border-white/8 backdrop-blur-2xl"
        style={{ background: "rgba(10,10,24,0.7)" }}
      >
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center shadow-lg shadow-indigo-500/30">
              <BrainCircuit className="h-5 w-5 text-white" />
            </div>
            <span className="font-bold text-xl tracking-tight text-white">
              Learn<span className="text-violet-400">ova</span>
            </span>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={() => router.push("/profile")}
              className="hidden sm:flex items-center gap-2 text-sm text-white/60 rounded-full px-3 py-1.5 border border-white/10 hover:border-indigo-500/40 hover:text-white/90 transition-all"
              style={{ background: "rgba(255,255,255,0.06)" }}
            >
              <span className="h-6 w-6 rounded-full overflow-hidden border border-white/15 shrink-0" style={{ background: "rgba(255,255,255,0.08)" }}>
                {avatarUrl ? (
                  <img src={avatarUrl} alt="Profile avatar" className="h-full w-full object-cover" />
                ) : (
                  <span className="h-full w-full flex items-center justify-center"><UserIcon className="h-3.5 w-3.5" /></span>
                )}
              </span>
              <span className="font-medium">{user?.username}</span>
            </button>
            <button
              onClick={handleLogout}
              className="flex items-center gap-1.5 text-sm text-white/50 hover:text-white/90 px-3 py-1.5 rounded-xl border border-white/10 hover:border-white/20 transition-all"
              style={{ background: "rgba(255,255,255,0.04)" }}
            >
              <LogOut className="h-4 w-4" />
              <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        </div>
      </header>

      <main className="relative z-10 max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-8">

        {/* ── Hero ── */}
        <section
          className="relative overflow-hidden rounded-3xl border border-white/10 p-8 sm:p-10"
          style={{ background: "rgba(255,255,255,0.04)", backdropFilter: "blur(24px)" }}
        >
          {/* gradient shine */}
          <div className="absolute inset-0 bg-gradient-to-br from-indigo-600/20 via-violet-600/10 to-teal-500/10 rounded-3xl" />
          <div className="absolute -top-16 -right-16 h-64 w-64 rounded-full bg-indigo-500/20 blur-3xl" />
          <div className="absolute -bottom-20 left-1/4 h-56 w-56 rounded-full bg-violet-500/15 blur-3xl" />

          <div className="relative z-10 flex flex-col sm:flex-row sm:items-center justify-between gap-6">
            <div>
              <div className="flex items-center gap-2 mb-3">
                <Zap className="h-4 w-4 text-teal-400" />
                <span className="text-xs font-semibold text-teal-400/80 uppercase tracking-widest">
                  AI Study Workspace
                </span>
              </div>
              <h1 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
                Welcome back,{" "}
                <span className="bg-gradient-to-r from-indigo-400 via-violet-400 to-teal-400 bg-clip-text text-transparent">
                  {firstName}!
                </span>
              </h1>
              <p className="text-white/50 mt-2 text-base max-w-lg">
                Upload your courses and let AI generate flashcards, summaries&nbsp;&amp; exams for you.
              </p>
            </div>
            <button
              onClick={() => router.push("/upload")}
              className="flex items-center gap-2 px-6 py-3 rounded-2xl font-semibold text-white shrink-0 transition-all hover:-translate-y-0.5 hover:shadow-2xl hover:shadow-indigo-500/30"
              style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}
            >
              <Upload className="h-4 w-4" />
              Upload Course
            </button>
          </div>
        </section>

        {/* ── Stats ── */}
        <section className="grid grid-cols-1 sm:grid-cols-3 gap-5">
          <StatCard
            label="Documents Ready"
            value={stats.documents}
            icon={BookOpen}
            grad="from-indigo-500 to-indigo-400"
            shadowColor="hover:shadow-indigo-500/20"
            href="/upload"
            loading={statsLoading}
          />
          <StatCard
            label="Flashcards Created"
            value={stats.flashcards}
            icon={Layers}
            grad="from-violet-500 to-violet-400"
            shadowColor="hover:shadow-violet-500/20"
            href="/flashcards"
            loading={statsLoading}
          />
          <StatCard
            label="Summaries Generated"
            value={stats.summaries}
            icon={FileText}
            grad="from-teal-500 to-teal-400"
            shadowColor="hover:shadow-teal-500/20"
            href="/summary"
            loading={statsLoading}
          />
        </section>

        {/* ── Recent Documents ── */}
        {documents.length > 0 && (
          <section>
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-sm font-semibold flex items-center gap-2 text-white/70 uppercase tracking-widest">
                <Clock className="h-4 w-4 text-white/30" />
                Recent Documents
              </h2>
              <button
                onClick={() => router.push("/upload")}
                className="text-xs text-white/40 hover:text-white/70 flex items-center gap-1 transition-colors"
              >
                View all <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {documents.map((doc) => (
                <button
                  key={doc.id}
                  className="text-left group"
                  onClick={() => router.push("/upload")}
                >
                  <div
                    className="rounded-2xl border border-white/10 p-4 flex items-start gap-3 transition-all duration-200 hover:-translate-y-0.5 hover:border-indigo-500/30 hover:shadow-xl hover:shadow-indigo-500/10 backdrop-blur-xl"
                    style={{ background: "rgba(255,255,255,0.04)" }}
                  >
                    <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-indigo-500/30 to-violet-500/30 border border-white/10 flex items-center justify-center shrink-0">
                      <FileText className="h-5 w-5 text-indigo-300" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="font-medium text-sm text-white/80 truncate group-hover:text-indigo-300 transition-colors">
                        {doc.original_filename}
                      </p>
                      <div className="flex items-center gap-2 mt-1.5">
                        <StatusPill status={doc.status} />
                        <span className="text-xs text-white/30">{doc.page_count} pages</span>
                      </div>
                    </div>
                  </div>
                </button>
              ))}
            </div>
          </section>
        )}

        {/* ── Study Tools ── */}
        <section className="pb-10">
          <h2 className="text-sm font-semibold flex items-center gap-2 mb-4 text-white/70 uppercase tracking-widest">
            <Sparkles className="h-4 w-4 text-white/30" />
            Study Tools
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {TOOLS.map((tool) => (
              <button
                key={tool.label}
                className="text-left group"
                onClick={() => router.push(tool.href)}
              >
                <div
                  className={`rounded-2xl border border-white/10 ${tool.border} p-5 flex items-start gap-4 transition-all duration-200 hover:-translate-y-1 hover:shadow-2xl ${tool.glow} backdrop-blur-xl h-full`}
                  style={{ background: "rgba(255,255,255,0.04)" }}
                >
                  <div
                    className={`h-11 w-11 rounded-xl bg-gradient-to-br ${tool.iconGrad} flex items-center justify-center shrink-0 shadow-lg group-hover:scale-110 transition-transform`}
                  >
                    <tool.icon className="h-5 w-5 text-white" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold text-sm text-white/80 group-hover:text-white transition-colors">
                      {tool.label}
                    </p>
                    <p className="text-xs text-white/40 mt-0.5 leading-relaxed">{tool.desc}</p>
                  </div>
                  <ChevronRight className="h-4 w-4 text-white/20 ml-auto mt-0.5 shrink-0 opacity-0 group-hover:opacity-100 group-hover:text-white/50 transition-all" />
                </div>
              </button>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
