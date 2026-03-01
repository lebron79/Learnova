"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Cookies from "js-cookie";
import {
  ArrowLeft,
  BookOpen,
  BrainCircuit,
  ChevronDown,
  GitBranch,
  Layers,
  Link2,
  Loader2,
  RefreshCw,
  Search,
  Sparkles,
  Unlink,
  X,
} from "lucide-react";
import { AnimatedBackground } from "@/components/animated-background";
import { conceptsApi, documentsApi } from "@/lib/api";
import { getTranslationParams } from "@/lib/language";
import {
  ConceptDetail,
  ConceptGraph,
  DocumentOut,
  EdgeType,
} from "@/types";
import { ConceptGraphView, GraphViewMode } from "@/components/concept-graph-view";

// ── Types ──────────────────────────────────────────────────────────────────────

interface ProgressState {
  done: number;
  total: number;
  raw: number;
}

// ── Helpers ────────────────────────────────────────────────────────────────────

function edgePill(type: EdgeType, targetName: string) {
  const styles: Record<EdgeType, string> = {
    part_of: "bg-indigo-500/20 text-indigo-300 border-indigo-500/30",
    related_to: "bg-teal-500/20 text-teal-300 border-teal-500/30",
  };
  const icons: Record<EdgeType, React.ReactNode> = {
    part_of: <Layers className="h-3 w-3 shrink-0" />,
    related_to: <Link2 className="h-3 w-3 shrink-0" />,
  };
  return (
    <span
      key={type + targetName}
      className={`inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full border ${styles[type]}`}
    >
      {icons[type]}
      <span className="truncate max-w-[120px]">{targetName}</span>
    </span>
  );
}

function ConceptCard({ concept }: { concept: ConceptDetail }) {
  const [open, setOpen] = useState(false);
  const hasEdges = concept.source_edges.length > 0;
  const hasEvidence = concept.chunk_links.some((lk) => lk.evidence);

  return (
    <div className="rounded-2xl border border-white/10 hover:border-indigo-500/30 backdrop-blur-xl transition-all hover:-translate-y-0.5 hover:shadow-xl hover:shadow-indigo-500/10 p-4 flex flex-col gap-3" style={{ background: "rgba(255,255,255,0.04)" }}>
      <div className="flex items-start justify-between gap-2">
        <p className="text-base font-semibold text-white/85 leading-snug">{concept.name}</p>
        {concept.source_edges.length > 0 && (
          <span className="text-xs text-white/30 whitespace-nowrap bg-white/8 px-1.5 py-0.5 rounded-full border border-white/10">
            {concept.source_edges.length} edge{concept.source_edges.length !== 1 ? "s" : ""}
          </span>
        )}
      </div>
      {concept.description && <p className="text-sm text-white/45 leading-snug">{concept.description}</p>}
      {hasEdges && <div className="flex flex-wrap gap-1.5">{concept.source_edges.map((e) => edgePill(e.edge_type, e.target_name || e.target_id.slice(0, 8)))}</div>}
      {hasEvidence && (
        <div>
          <button className="text-xs text-white/30 flex items-center gap-1 hover:text-white/60 transition-colors" onClick={() => setOpen((p) => !p)}>
            <ChevronDown className={`h-3 w-3 transition-transform ${open ? "rotate-180" : ""}`} />
            {open ? "Hide" : "Show"} evidence
          </button>
          {open && (
            <div className="mt-2 space-y-1.5">
              {concept.chunk_links.filter((lk) => lk.evidence).slice(0, 3).map((lk) => (
                <blockquote key={lk.chunk_id} className="border-l-2 border-indigo-500/30 pl-2 text-xs text-white/35 italic line-clamp-3">{lk.evidence}</blockquote>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function ExtractionProgress({ progress }: { progress: ProgressState }) {
  const pct = progress.total > 0 ? Math.round((progress.done / progress.total) * 100) : 0;
  return (
    <div className="rounded-2xl border border-indigo-500/30 p-5 space-y-3 backdrop-blur-xl" style={{ background: "rgba(99,102,241,0.08)" }}>
      <div className="flex items-center justify-between text-sm">
        <span className="flex items-center gap-2 font-medium text-white/70"><Loader2 className="h-4 w-4 animate-spin text-indigo-400" />Extracting concepts…</span>
        <span className="text-white/30">{progress.done}/{progress.total || "?"} batches{progress.raw > 0 && ` · ${progress.raw} found so far`}</span>
      </div>
      <div className="h-2 w-full rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
        <div className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all duration-300" style={{ width: `${pct}%` }} />
      </div>
      <p className="text-xs text-white/30">Running parallel LLM batches via Ollama — typically 30–90 seconds.</p>
    </div>
  );
}

function GraphStats({ graph }: { graph: ConceptGraph }) {
  const partOf = graph.edges.filter((e) => e.edge_type === "part_of").length;
  const relatedTo = graph.edges.filter((e) => e.edge_type === "related_to").length;
  const stats = [
    { label: "Concepts", value: graph.node_count, icon: BrainCircuit, grad: "from-indigo-500 to-indigo-400" },
    { label: "Total Edges", value: graph.edge_count, icon: GitBranch, grad: "from-violet-500 to-violet-400" },
    { label: "part_of", value: partOf, icon: Layers, grad: "from-indigo-500 to-indigo-400" },
    { label: "related_to", value: relatedTo, icon: Link2, grad: "from-teal-500 to-teal-400" },
  ];
  return (
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
      {stats.map((s) => (
        <div key={s.label} className="rounded-2xl border border-white/10 p-4 backdrop-blur-xl" style={{ background: "rgba(255,255,255,0.04)" }}>
          <div className="flex items-center justify-between mb-2">
            <p className="text-xs text-white/40">{s.label}</p>
            <div className={`h-7 w-7 rounded-lg bg-gradient-to-br ${s.grad} flex items-center justify-center`}><s.icon className="h-3.5 w-3.5 text-white" /></div>
          </div>
          <p className={`text-2xl font-bold bg-gradient-to-r ${s.grad} bg-clip-text text-transparent`}>{s.value}</p>
        </div>
      ))}
    </div>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function ConceptsPage() {
  const router = useRouter();

  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [selectedDocId, setSelectedDocId] = useState<string>("");
  const [concepts, setConcepts] = useState<ConceptDetail[]>([]);
  const [graph, setGraph] = useState<ConceptGraph | null>(null);
  const [search, setSearch] = useState("");
  const [graphViewMode, setGraphViewMode] = useState<GraphViewMode>("radial");

  const [loadingDocs, setLoadingDocs] = useState(true);
  const [loadingConcepts, setLoadingConcepts] = useState(false);
  const [extracting, setExtracting] = useState(false);
  const [progress, setProgress] = useState<ProgressState | null>(null);
  const [doneMsg, setDoneMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const abortRef = useRef<AbortController | null>(null);

  // ── Auth guard ────────────────────────────────────────────────────────────
  useEffect(() => {
    if (!Cookies.get("access_token")) router.push("/login");
  }, [router]);

  // ── Load documents on mount ───────────────────────────────────────────────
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

  // ── Load concepts when document changes ───────────────────────────────────
  const loadConcepts = useCallback(async (docId: string) => {
    if (!docId) return;
    setLoadingConcepts(true);
    setError(null);
    try {
      const languageParams = getTranslationParams();
      const [conceptsRes, graphRes] = await Promise.all([
        conceptsApi.listByDocument(docId, languageParams),
        conceptsApi.getGraph(docId, languageParams),
      ]);
      setConcepts(conceptsRes.data as ConceptDetail[]);
      setGraph(graphRes.data as ConceptGraph);
    } catch {
      setConcepts([]);
      setGraph(null);
    } finally {
      setLoadingConcepts(false);
    }
  }, []);

  useEffect(() => {
    if (selectedDocId) {
      setDoneMsg(null);
      setProgress(null);
      setSearch("");
      loadConcepts(selectedDocId);
    }
  }, [selectedDocId, loadConcepts]);

  // ── Streaming extraction ───────────────────────────────────────────────────
  async function handleExtract() {
    if (!selectedDocId || extracting) return;
    setExtracting(true);
    setProgress({ done: 0, total: 0, raw: 0 });
    setDoneMsg(null);
    setError(null);
    setSearch("");
    try {
      const result = await conceptsApi.extractStream(
        selectedDocId,
        (done, total, raw) => setProgress({ done, total, raw }),
      );
      setDoneMsg((result as { message?: string })?.message ?? "Extraction complete.");
      await loadConcepts(selectedDocId);
    } catch (err: unknown) {
      setError((err as Error)?.message ?? "Extraction failed.");
    } finally {
      setExtracting(false);
      setProgress(null);
    }
  }

  const selectedDoc = documents.find((d) => d.id === selectedDocId);

  // ── Filtered list ──────────────────────────────────────────────────────────
  const filtered = search.trim()
    ? concepts.filter(
        (c) =>
          c.name.toLowerCase().includes(search.toLowerCase()) ||
          c.description?.toLowerCase().includes(search.toLowerCase()),
      )
    : concepts;

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <div className="min-h-screen relative" style={{ background: "#0a0a18" }}>
      <AnimatedBackground />
      <div className="pointer-events-none fixed inset-0 z-[1] overflow-hidden">
        <div className="absolute top-[-20%] right-[-10%] h-[600px] w-[600px] rounded-full bg-indigo-600/15 blur-[140px]" />
        <div className="absolute bottom-[-15%] left-[-8%] h-[500px] w-[500px] rounded-full bg-violet-600/15 blur-[140px]" />
      </div>
      <div className="pointer-events-none fixed inset-0 z-[1]" style={{ backgroundImage: "radial-gradient(rgba(255,255,255,0.04) 1px, transparent 1px)", backgroundSize: "40px 40px" }} />

      <header className="sticky top-0 z-30 border-b border-white/8 backdrop-blur-2xl" style={{ background: "rgba(10,10,24,0.7)" }}>
        <div className="max-w-6xl mx-auto px-4 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button onClick={() => router.push("/dashboard")} className="flex items-center gap-1.5 text-sm text-white/50 hover:text-white/90 transition-colors"><ArrowLeft className="h-4 w-4" /> Dashboard</button>
            <span className="text-white/20">|</span>
            <div className="flex items-center gap-2">
              <div className="h-7 w-7 rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center"><BrainCircuit className="h-4 w-4 text-white" /></div>
              <span className="font-bold text-base text-white flex items-center gap-2"><GitBranch className="h-4 w-4 text-indigo-400" /> Knowledge Graph</span>
            </div>
          </div>

          {!loadingDocs && documents.length > 0 && (
            <div className="flex items-center gap-2">
              <BookOpen className="h-4 w-4 text-white/30" />
              <select className="text-sm px-3 py-1.5 rounded-xl border border-white/10 text-white/70 outline-none focus:border-indigo-500/50" style={{ background: "rgba(255,255,255,0.06)" }} value={selectedDocId} onChange={(e) => setSelectedDocId(e.target.value)} disabled={extracting}>
                {documents.map((d) => <option key={d.id} value={d.id} style={{ background: "#0a0a18" }}>{d.original_filename.length > 40 ? d.original_filename.slice(0, 37) + "…" : d.original_filename}</option>)}
              </select>
            </div>
          )}
        </div>
      </header>

      <main className="relative z-10 max-w-6xl mx-auto px-4 py-8 space-y-8">
        {selectedDoc && (
          <section className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h1 className="text-2xl font-bold text-white tracking-tight">Concepts</h1>
              <p className="text-white/40 text-sm mt-0.5">{selectedDoc.original_filename} — {selectedDoc.page_count} page{selectedDoc.page_count !== 1 ? "s" : ""}</p>
            </div>
            <div className="flex gap-2">
              {concepts.length > 0 && !extracting && (
                <button onClick={() => loadConcepts(selectedDocId)} disabled={loadingConcepts} className="flex items-center gap-1.5 px-4 py-2 rounded-xl border border-white/10 text-sm text-white/60 hover:text-white/90 hover:border-white/20 transition-all disabled:opacity-50" style={{ background: "rgba(255,255,255,0.04)" }}>
                  <RefreshCw className={`h-4 w-4 ${loadingConcepts ? "animate-spin" : ""}`} /> Refresh
                </button>
              )}
              <button onClick={handleExtract} disabled={extracting || !selectedDocId} className="flex items-center gap-1.5 px-4 py-2 rounded-xl text-sm font-semibold text-white transition-all hover:-translate-y-0.5 hover:shadow-lg hover:shadow-indigo-500/20 disabled:opacity-50" style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}>
                {extracting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                {concepts.length > 0 ? "Re-extract" : "Extract Concepts"}
              </button>
            </div>
          </section>
        )}

        {extracting && progress && <ExtractionProgress progress={progress} />}

        {doneMsg && !extracting && (
          <div className="rounded-xl border border-teal-500/30 px-4 py-3 text-sm text-teal-300 flex items-center justify-between" style={{ background: "rgba(20,184,166,0.08)" }}>
            <span>{doneMsg}</span>
            <button onClick={() => setDoneMsg(null)}><X className="h-4 w-4" /></button>
          </div>
        )}

        {error && (
          <div className="rounded-xl border border-white/20 px-4 py-3 text-sm text-white/60 flex items-start justify-between gap-3" style={{ background: "rgba(255,255,255,0.06)" }}>
            <span className="whitespace-pre-wrap break-words">{error}</span>
            <button className="shrink-0" onClick={() => setError(null)}><X className="h-4 w-4" /></button>
          </div>
        )}

        {loadingDocs && <div className="flex items-center gap-2 text-white/40"><Loader2 className="h-4 w-4 animate-spin" /> Loading documents…</div>}

        {!loadingDocs && documents.length === 0 && (
          <div className="rounded-2xl border border-white/10 py-12 text-center backdrop-blur-xl" style={{ background: "rgba(255,255,255,0.04)" }}>
            <BookOpen className="h-8 w-8 mx-auto text-white/20 mb-3" />
            <p className="font-medium text-white/60">No ready documents found</p>
            <p className="text-sm text-white/30 mt-1">Upload and process a PDF first.</p>
            <button onClick={() => router.push("/upload")} className="mt-4 px-4 py-2 rounded-xl text-sm font-semibold text-white" style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}>Upload a document</button>
          </div>
        )}

        {loadingConcepts && <div className="flex items-center gap-2 text-white/40"><Loader2 className="h-4 w-4 animate-spin" /> Loading concepts…</div>}

        {graph && graph.node_count > 0 && !loadingConcepts && !extracting && <GraphStats graph={graph} />}

        {graph && graph.node_count > 0 && !loadingConcepts && !extracting && (
          <section className="flex items-center justify-end">
            <div className="inline-flex rounded-xl border border-white/10 p-1" style={{ background: "rgba(255,255,255,0.04)" }}>
              <button
                onClick={() => setGraphViewMode("radial")}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${graphViewMode === "radial" ? "text-white" : "text-white/45 hover:text-white/75"}`}
                style={graphViewMode === "radial" ? { background: "rgba(99,102,241,0.35)" } : undefined}
              >
                Radial View
              </button>
              <button
                onClick={() => setGraphViewMode("layered")}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${graphViewMode === "layered" ? "text-white" : "text-white/45 hover:text-white/75"}`}
                style={graphViewMode === "layered" ? { background: "rgba(20,184,166,0.28)" } : undefined}
              >
                Layered View
              </button>
            </div>
          </section>
        )}

        {graph && graph.node_count > 0 && !loadingConcepts && !extracting && (
          <ConceptGraphView graph={graph} concepts={concepts} search={search} mode={graphViewMode} />
        )}

        {!loadingConcepts && !extracting && concepts.length === 0 && selectedDoc && (
          <div className="rounded-2xl border border-white/10 py-12 text-center backdrop-blur-xl" style={{ background: "rgba(255,255,255,0.04)" }}>
            <Unlink className="h-8 w-8 mx-auto text-white/20 mb-3" />
            <p className="font-medium text-white/60">No concepts yet</p>
            <p className="text-sm text-white/30 mt-1">Click <span className="font-semibold text-white/50">Extract Concepts</span> to analyse this document with an LLM and build a knowledge graph.</p>
          </div>
        )}

        {!loadingConcepts && !extracting && concepts.length > 0 && (
          <section className="space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center gap-3">
              <div className="relative flex-1 max-w-sm">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-white/30" />
                <input type="text" placeholder="Search concepts…" value={search} onChange={(e) => setSearch(e.target.value)}
                  className="w-full pl-9 pr-8 py-2 text-sm rounded-xl border border-white/10 text-white placeholder-white/25 outline-none focus:border-indigo-500/60 transition-all"
                  style={{ background: "rgba(255,255,255,0.06)" }} />
                {search && <button className="absolute right-2 top-1/2 -translate-y-1/2 text-white/30 hover:text-white/60" onClick={() => setSearch("")}><X className="h-3.5 w-3.5" /></button>}
              </div>
              <div className="flex items-center gap-3 text-xs text-white/30 ml-auto">
                <span className="font-medium text-white/60">{filtered.length}{filtered.length !== concepts.length && `/${concepts.length}`}</span>
                <span className="flex items-center gap-1"><span className="inline-block w-2.5 h-2.5 rounded-full bg-indigo-400" /> part_of</span>
                <span className="flex items-center gap-1"><span className="inline-block w-2.5 h-2.5 rounded-full bg-teal-400" /> related_to</span>
              </div>
            </div>
            {filtered.length > 0 ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">{filtered.map((c) => <ConceptCard key={c.id} concept={c} />)}</div>
            ) : (
              <div className="text-center py-8 text-white/30 text-sm">No concepts match &ldquo;{search}&rdquo;</div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
