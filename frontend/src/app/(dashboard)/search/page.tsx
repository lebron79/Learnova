"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Cookies from "js-cookie";
import {
  Search,
  FileText,
  ArrowLeft,
  BrainCircuit,
  Loader2,
  BookOpen,
  AlertCircle,
  BarChart3,
} from "lucide-react";
import { AnimatedBackground } from "@/components/animated-background";
import { searchApi, documentsApi } from "@/lib/api";
import { SearchResultItem, DocumentOut } from "@/types";

// ── Helpers ────────────────────────────────────────────────────────────────────

function chunkTypeBadge(type: SearchResultItem["chunk_type"]) {
  const map = {
    text:   "bg-indigo-500/20 text-indigo-300 border border-indigo-500/30",
    ocr:    "bg-violet-500/20 text-violet-300 border border-violet-500/30",
    figure: "bg-teal-500/20 text-teal-300 border border-teal-500/30",
  };
  return (
    <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${map[type]}`}>
      {type.toUpperCase()}
    </span>
  );
}

function ScoreBar({ score }: { score: number }) {
  const pct = Math.round(score * 100);
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-20 rounded-full bg-white/10 overflow-hidden">
        <div className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all" style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs text-white/40 tabular-nums">{pct}%</span>
    </div>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function SearchPage() {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);

  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState(5);
  const [results, setResults] = useState<SearchResultItem[]>([]);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState(false);

  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);

  const [status, setStatus] = useState<{
    total_chunks: number;
    embedded_chunks: number;
    coverage_pct: number;
  } | null>(null);

  // ── Auth guard ────────────────────────────────────────────────────────────
  useEffect(() => {
    if (!Cookies.get("access_token")) router.push("/login");
  }, [router]);

  // ── Load documents + coverage ─────────────────────────────────────────────
  useEffect(() => {
    documentsApi.list().then((r) => setDocuments(r.data)).catch(() => {});
    searchApi.status().then((r) => setStatus(r.data)).catch(() => {});
  }, []);

  // ── Search ─────────────────────────────────────────────────────────────────
  async function handleSearch(e?: React.FormEvent) {
    e?.preventDefault();
    const q = query.trim();
    if (!q) return;

    setSearching(true);
    setSearchError(null);
    setHasSearched(true);

    try {
      const res = await searchApi.search({
        query: q,
        top_k: topK,
        document_ids: selectedDocIds.length ? selectedDocIds : undefined,
      });
      setResults(res.data.results);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Search failed. Please try again.";
      setSearchError(detail);
      setResults([]);
    } finally {
      setSearching(false);
    }
  }

  function toggleDoc(id: string) {
    setSelectedDocIds((prev) =>
      prev.includes(id) ? prev.filter((d) => d !== id) : [...prev, id]
    );
  }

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
        <div className="max-w-4xl mx-auto px-4 h-16 flex items-center gap-4">
          <button onClick={() => router.push("/dashboard")} className="flex items-center gap-1.5 text-sm text-white/50 hover:text-white/90 transition-colors">
            <ArrowLeft className="h-4 w-4" /> Dashboard
          </button>
          <span className="text-white/20">|</span>
          <div className="flex items-center gap-2">
            <div className="h-7 w-7 rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center">
              <BrainCircuit className="h-4 w-4 text-white" />
            </div>
            <span className="font-bold text-base text-white flex items-center gap-2">
              <Search className="h-4 w-4 text-indigo-400" /> Semantic Search
            </span>
          </div>
        </div>
      </header>

      <main className="relative z-10 max-w-4xl mx-auto px-4 py-8 space-y-6">

        {/* Coverage card */}
        {status && (
          <div className="rounded-2xl border border-indigo-500/30 px-4 py-3 flex items-center gap-3" style={{ background: "rgba(99,102,241,0.08)" }}>
            <BarChart3 className="h-5 w-5 text-indigo-400 shrink-0" />
            <p className="text-sm text-white/60">
              <span className="font-medium text-white/80">{status.embedded_chunks}</span> / {status.total_chunks} chunks embedded
              <span className="ml-2 text-xs text-white/30">({status.coverage_pct}% coverage)</span>
            </p>
          </div>
        )}

        {/* Search form */}
        <form onSubmit={handleSearch}>
          <div className="rounded-2xl border border-white/10 p-5 space-y-4 backdrop-blur-xl" style={{ background: "rgba(255,255,255,0.04)" }}>
            <p className="text-xs font-semibold text-white/50 uppercase tracking-widest">Ask anything about your documents</p>
            <div className="flex gap-2">
              <div className="relative flex-1">
                <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-white/30 pointer-events-none" />
                <input
                  ref={inputRef}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="e.g. What are the main risk factors?"
                  disabled={searching}
                  className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-white/10 text-white text-sm placeholder-white/25 outline-none focus:border-indigo-500/60 focus:ring-1 focus:ring-indigo-500/30 transition-all"
                  style={{ background: "rgba(255,255,255,0.06)" }}
                />
              </div>
              <button type="submit" disabled={searching || !query.trim()} className="flex items-center gap-1.5 px-5 py-2.5 rounded-xl text-sm font-semibold text-white transition-all hover:-translate-y-0.5 hover:shadow-lg hover:shadow-indigo-500/20 disabled:opacity-50" style={{ background: "linear-gradient(135deg, #6366f1, #8b5cf6)" }}>
                {searching ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
                Search
              </button>
            </div>
            <div className="flex flex-wrap items-center gap-4 text-sm text-white/40">
              <label className="flex items-center gap-1.5">
                <span>Top</span>
                <select value={topK} onChange={(e) => setTopK(Number(e.target.value))} className="px-2 py-0.5 rounded-lg border border-white/10 text-sm text-white/60 outline-none" style={{ background: "rgba(255,255,255,0.06)" }}>
                  {[3, 5, 10, 20].map((n) => <option key={n} value={n} style={{ background: "#0a0a18" }}>{n}</option>)}
                </select>
                <span>results</span>
              </label>
              {documents.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  <span className="self-center text-white/30">Filter:</span>
                  {documents.map((doc) => (
                    <button key={doc.id} type="button" onClick={() => toggleDoc(doc.id)}
                      className={`text-xs px-2 py-0.5 rounded-full border transition-colors ${
                        selectedDocIds.includes(doc.id)
                          ? "bg-indigo-500/20 text-indigo-300 border-indigo-500/40"
                          : "border-white/20 text-white/40 hover:border-indigo-500/30 hover:text-white/60"
                      }`}>
                      {doc.original_filename.length > 24 ? doc.original_filename.slice(0, 21) + "…" : doc.original_filename}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </form>

        {searchError && (
          <div className="flex items-start gap-3 p-4 rounded-xl border border-white/20 text-white/60" style={{ background: "rgba(255,255,255,0.06)" }}>
            <AlertCircle className="h-5 w-5 mt-0.5 shrink-0 text-violet-400" />
            <p className="text-sm">{searchError}</p>
          </div>
        )}

        {hasSearched && !searching && !searchError && (
          <section>
            <p className="text-sm text-white/30 mb-3">
              {results.length === 0
                ? "No results found. Try a different query or upload more documents."
                : `${results.length} result${results.length !== 1 ? "s" : ""} for "${query}"`}
            </p>
            <div className="space-y-3">
              {results.map((item) => (
                <div key={item.chunk_id} className="rounded-2xl border border-white/10 p-4 space-y-2 backdrop-blur-xl hover:border-indigo-500/30 transition-all" style={{ background: "rgba(255,255,255,0.04)" }}>
                  <div className="flex flex-wrap items-center gap-2">
                    <FileText className="h-4 w-4 text-indigo-400 shrink-0" />
                    <span className="text-sm font-medium text-white/80 truncate max-w-[240px]">{item.original_filename}</span>
                    <span className="text-xs text-white/30">p.{item.page_start}{item.page_end !== item.page_start ? `–${item.page_end}` : ""}</span>
                    {chunkTypeBadge(item.chunk_type)}
                    <div className="ml-auto"><ScoreBar score={item.score} /></div>
                  </div>
                  {item.heading && (
                    <p className="text-xs font-semibold text-indigo-400 flex items-center gap-1">
                      <BookOpen className="h-3 w-3" />{item.heading}
                    </p>
                  )}
                  <p className="text-sm text-white/50 leading-relaxed line-clamp-4">{item.content}</p>
                </div>
              ))}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
