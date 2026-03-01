"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Cookies from "js-cookie";
import { Upload, FileText, Trash2, CheckCircle2, AlertCircle, Loader2, ArrowLeft, BrainCircuit } from "lucide-react";
import { documentsApi } from "@/lib/api";
import { AnimatedBackground } from "@/components/animated-background";
import { DocumentOut, IngestionResult } from "@/types";

// ── Helpers ────────────────────────────────────────────────────────────────────

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function statusBadge(status: DocumentOut["status"]) {
  const map: Record<string, { label: string; className: string }> = {
    ready:      { label: "Ready",      className: "bg-teal-500/20 text-teal-300 border border-teal-500/30" },
    processing: { label: "Processing", className: "bg-indigo-500/20 text-indigo-300 border border-indigo-500/30" },
    pending:    { label: "Pending",    className: "bg-violet-500/20 text-violet-300 border border-violet-500/30" },
    error:      { label: "Error",      className: "bg-white/10 text-white/50 border border-white/20" },
  };
  const s = map[status] ?? map.pending;
  return (
    <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${s.className}`}>
      {s.label}
    </span>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function UploadPage() {
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(true);

  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<string | null>(null);
  const [uploadPct, setUploadPct] = useState(0);
  const [uploadStep, setUploadStep] = useState("");
  const [result, setResult] = useState<IngestionResult | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  // ── Auth guard ────────────────────────────────────────────────────────────
  useEffect(() => {
    if (!Cookies.get("access_token")) router.push("/login");
  }, [router]);

  // ── Load existing documents ───────────────────────────────────────────────
  const loadDocuments = useCallback(async () => {
    try {
      const res = await documentsApi.list();
      setDocuments(res.data);
    } catch {
      // silently ignore – user will see empty list
    } finally {
      setLoadingDocs(false);
    }
  }, []);

  useEffect(() => {
    loadDocuments();
  }, [loadDocuments]);

  // ── Upload handler ────────────────────────────────────────────────────────
  async function handleUpload(file: File) {
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setUploadError("Only PDF files are supported.");
      return;
    }

    setUploading(true);
    setUploadError(null);
    setResult(null);
    setUploadPct(0);
    setUploadProgress(`Uploading "${file.name}"…`);

    const STAGES: Array<{ label: string; target: number; delay: number }> = [
      { label: `Uploading "${file.name}"…`,       target: 15,  delay: 800  },
      { label: "Extracting text from pages…",      target: 35,  delay: 2000 },
      { label: "Running OCR on scanned pages…",    target: 55,  delay: 4000 },
      { label: "Detecting figures (Surya)…",        target: 75,  delay: 5000 },
      { label: "Chunking & embedding…",             target: 90,  delay: 3000 },
      { label: "Saving to database…",               target: 97,  delay: 1000 },
    ];
    const intervals: ReturnType<typeof setInterval>[] = [];
    let stageIdx = 0;
    const advance = () => {
      if (stageIdx >= STAGES.length) {
        setUploadStep("Finalising…");
        const creep = setInterval(() => {
          setUploadPct((p) => { if (p >= 99) { clearInterval(creep); return p; } return p + 0.06; });
        }, 400);
        intervals.push(creep);
        return;
      }
      const { label, target, delay } = STAGES[stageIdx];
      setUploadStep(label);
      const TICK = 120;
      const steps = Math.max(1, Math.floor(delay / TICK));
      let tick = 0;
      const interval = setInterval(() => {
        tick++;
        setUploadPct((prev) => Math.min(prev + (target - prev) * (tick / steps), target));
        if (tick >= steps) { clearInterval(interval); stageIdx++; advance(); }
      }, TICK);
      intervals.push(interval);
    };
    advance();

    try {
      const res = await documentsApi.upload(file);
      intervals.forEach(clearInterval);
      setUploadPct(100);
      setUploadStep("Done!");
      const ingestion: IngestionResult = res.data;
      setResult(ingestion);
      setUploadProgress(null);
      await loadDocuments(); // refresh list
    } catch (err: unknown) {
      intervals.forEach(clearInterval);
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        "Upload failed. Please try again.";
      setUploadError(detail);
      setUploadProgress(null);
    } finally {
      setUploading(false);
      setUploadPct(0);
      setUploadStep("");
    }
  }

  function onFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) handleUpload(file);
    e.target.value = ""; // reset so same file can be re-selected
  }

  // ── Drag & Drop ───────────────────────────────────────────────────────────
  function onDrop(e: React.DragEvent) {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) handleUpload(file);
  }

  // ── Delete document ───────────────────────────────────────────────────────
  async function handleDelete(id: string) {
    try {
      await documentsApi.delete(id);
      setDocuments((prev) => prev.filter((d) => d.id !== id));
    } catch {
      alert("Failed to delete document.");
    }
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

      {/* Header */}
      <header className="sticky top-0 z-30 border-b border-white/8 backdrop-blur-2xl" style={{ background: "rgba(10,10,24,0.7)" }}>
        <div className="max-w-4xl mx-auto px-4 h-16 flex items-center gap-4">
          <button onClick={() => router.push("/dashboard")} className="flex items-center gap-1.5 text-sm text-white/50 hover:text-white/90 transition-colors">
            <ArrowLeft className="h-4 w-4" />
            Dashboard
          </button>
          <span className="text-white/20">|</span>
          <div className="flex items-center gap-2">
            <div className="h-7 w-7 rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center">
              <BrainCircuit className="h-4 w-4 text-white" />
            </div>
            <span className="font-bold text-base text-white">Upload Course PDF</span>
          </div>
        </div>
      </header>

      <main className="relative z-10 max-w-4xl mx-auto px-4 py-10 space-y-8">

        {/* Drop zone */}
        <div className="rounded-2xl border border-white/10 p-6 backdrop-blur-xl" style={{ background: "rgba(255,255,255,0.04)" }}>
          <p className="text-xs font-semibold text-white/50 uppercase tracking-widest mb-4">Select or drop a PDF</p>
          <div
            role="button"
            tabIndex={0}
            onClick={() => !uploading && fileInputRef.current?.click()}
            onKeyDown={(e) => e.key === "Enter" && !uploading && fileInputRef.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            className={`border-2 border-dashed rounded-xl flex flex-col items-center justify-center gap-3 py-14 cursor-pointer transition-all select-none ${
              dragging ? "border-indigo-500/60 bg-indigo-500/10" : "border-white/20 hover:border-indigo-500/40 hover:bg-white/5"
            } ${uploading ? "pointer-events-none opacity-60" : ""}`}
          >
            {uploading ? (
              <div className="w-full px-6 space-y-3">
                <div className="flex items-center justify-between text-sm">
                  <span className="flex items-center gap-2 font-medium text-white/70"><Loader2 className="h-4 w-4 animate-spin text-indigo-400" />{uploadStep}</span>
                  <span className="text-white/30">{Math.round(uploadPct)}%</span>
                </div>
                <div className="h-2 w-full rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
                  <div className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all duration-300" style={{ width: `${uploadPct}%` }} />
                </div>
                <p className="text-xs text-white/30 text-center">Processing your PDF — extracting text, figures & embeddings…</p>
              </div>
            ) : (
              <>
                <div className="h-14 w-14 rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center shadow-lg shadow-indigo-500/30">
                  <Upload className="h-7 w-7 text-white" />
                </div>
                <p className="text-sm text-white/60 text-center">
                  Drag & drop a PDF here, or <span className="text-indigo-400 font-semibold">click to browse</span>
                </p>
                <p className="text-xs text-white/30">Max 50 MB — PDF only</p>
              </>
            )}
          </div>
          <input ref={fileInputRef} type="file" accept="application/pdf" className="hidden" onChange={onFileChange} />
        </div>

        {/* Upload result */}
        {result && (
          <div className="flex items-start gap-3 p-4 rounded-xl border border-teal-500/30 text-teal-300" style={{ background: "rgba(20,184,166,0.08)" }}>
            <CheckCircle2 className="h-5 w-5 mt-0.5 shrink-0" />
            <div>
              <p className="font-medium text-sm">{result.message}</p>
              <ul className="mt-1 text-xs space-y-0.5 text-teal-400/80">
                <li>Pages extracted: <strong>{result.page_count}</strong></li>
                <li>Chunks created: <strong>{result.chunk_count}</strong></li>
                {result.ocr_page_count > 0 && (
                  <li>Scanned pages (OCR): <strong>{result.ocr_page_count}</strong></li>
                )}
                {result.figure_count > 0 && (
                  <li>Figures indexed: <strong>{result.figure_count}</strong></li>
                )}
              </ul>
            </div>
          </div>
        )}

        {/* Upload error */}
        {uploadError && (
          <div className="flex items-start gap-3 p-4 rounded-xl border border-white/20 text-white/70" style={{ background: "rgba(255,255,255,0.06)" }}>
            <AlertCircle className="h-5 w-5 mt-0.5 shrink-0 text-violet-400" />
            <p className="text-sm">{uploadError}</p>
          </div>
        )}

        {/* Document list */}
        <section>
          <h2 className="text-sm font-semibold text-white/50 uppercase tracking-widest mb-4">Uploaded Documents</h2>

          {loadingDocs ? (
            <p className="text-sm text-white/30 animate-pulse">Loading…</p>
          ) : documents.length === 0 ? (
            <p className="text-sm text-white/30">No documents yet. Upload your first PDF above.</p>
          ) : (
            <div className="space-y-3">
              {documents.map((doc) => (
                <div key={doc.id} className="rounded-2xl border border-white/10 p-4 flex items-center gap-4 backdrop-blur-xl hover:border-indigo-500/30 transition-all" style={{ background: "rgba(255,255,255,0.04)" }}>
                  <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-indigo-500/30 to-violet-500/30 border border-white/10 flex items-center justify-center shrink-0">
                    <FileText className="h-5 w-5 text-indigo-300" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="font-medium text-sm text-white/80 truncate">{doc.original_filename}</p>
                    <p className="text-xs text-white/30 mt-0.5">
                      {formatBytes(doc.file_size)} · {doc.page_count} pages · {new Date(doc.created_at).toLocaleDateString()}
                    </p>
                  </div>
                  {statusBadge(doc.status)}
                  <button
                    className="text-white/30 hover:text-violet-400 transition-colors shrink-0 p-1"
                    onClick={() => handleDelete(doc.id)}
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
