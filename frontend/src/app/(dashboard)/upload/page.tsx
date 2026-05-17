"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Cookies from "js-cookie";
import { Upload, FileText, Trash2, CheckCircle2, AlertCircle, Loader2, ArrowLeft, BrainCircuit, FolderPlus, FolderOpen, MoveRight } from "lucide-react";
import { LearningPageHeader, learningMainClass, learningPanelClass } from "@/components/learning-shell";
import { documentsApi, repositoriesApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import { formatDateYmd } from "@/lib/utils";
import { DocumentOut, IngestionResult, RepositoryOut } from "@/types";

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

function pickBestPerFilename(docs: DocumentOut[]): DocumentOut[] {
  const score = (d: DocumentOut) => {
    if (d.status === "ready") return 4;
    if (d.status === "processing") return 3;
    if (d.status === "pending") return 2;
    return 1; // error
  };
  const byName = new Map<string, DocumentOut>();
  for (const d of docs) {
    const key = d.original_filename;
    const prev = byName.get(key);
    if (!prev) {
      byName.set(key, d);
      continue;
    }
    const prevScore = score(prev);
    const nextScore = score(d);
    if (nextScore > prevScore) {
      byName.set(key, d);
      continue;
    }
    if (nextScore === prevScore) {
      byName.set(
        key,
        new Date(d.created_at).getTime() > new Date(prev.created_at).getTime() ? d : prev
      );
    }
  }
  return Array.from(byName.values()).sort(
    (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function UploadPage() {
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [repositories, setRepositories] = useState<RepositoryOut[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [loadingRepositories, setLoadingRepositories] = useState(true);

  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [creatingRepository, setCreatingRepository] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<string | null>(null);
  const [uploadPct, setUploadPct] = useState(0);
  const [uploadStep, setUploadStep] = useState("");
  const [result, setResult] = useState<IngestionResult | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [repositoryError, setRepositoryError] = useState<string | null>(null);
  const [repositoryName, setRepositoryName] = useState("");
  const [selectedRepositoryId, setSelectedRepositoryId] = useState<string>("");
  const [inspectedRepositoryId, setInspectedRepositoryId] = useState<string>("");
  const [moveTargets, setMoveTargets] = useState<Record<string, string>>({});

  // ── Auth guard ────────────────────────────────────────────────────────────
  useEffect(() => {
    if (!Cookies.get("access_token")) router.push("/login");
  }, [router]);

  // ── Load existing documents ───────────────────────────────────────────────
  const loadDocuments = useCallback(async () => {
    try {
      const res = await documentsApi.list();
      const docs = pickBestPerFilename(res.data as DocumentOut[]);
      setDocuments(docs);
      setMoveTargets((prev) => {
        const next: Record<string, string> = {};
        for (const doc of docs) {
          next[doc.id] = prev[doc.id] ?? doc.repository_id ?? "";
        }
        return next;
      });
    } catch {
      // silently ignore – user will see empty list
    } finally {
      setLoadingDocs(false);
    }
  }, []);

  const loadRepositories = useCallback(async () => {
    try {
      const res = await repositoriesApi.list();
      const repos = res.data as RepositoryOut[];
      setRepositories(repos);
      setInspectedRepositoryId((prev) => prev || repos[0]?.id || "");
    } catch {
      // silently ignore
    } finally {
      setLoadingRepositories(false);
    }
  }, []);

  useEffect(() => {
    loadDocuments();
    loadRepositories();
  }, [loadDocuments, loadRepositories]);

  // Poll while at least one document is still processing.
  useEffect(() => {
    if (!documents.some((d) => d.status === "processing" || d.status === "pending")) return;
    const timer = setInterval(() => {
      loadDocuments();
    }, 4000);
    return () => clearInterval(timer);
  }, [documents, loadDocuments]);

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
      { label: "Queuing background ingestion…",     target: 75,  delay: 1000 },
      { label: "Finishing upload request…",         target: 97,  delay: 600  },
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
      const res = await documentsApi.upload(file, selectedRepositoryId || null);
      intervals.forEach(clearInterval);
      setUploadPct(100);
      setUploadStep("Done!");
      const ingestion: IngestionResult = res.data;
      setResult(ingestion);
      setUploadProgress(null);
      await loadDocuments(); // refresh list
      await loadRepositories();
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

  async function handleCreateRepository() {
    const name = repositoryName.trim();
    if (!name) return;
    setCreatingRepository(true);
    setRepositoryError(null);
    try {
      const res = await repositoriesApi.create({ name });
      const repo = res.data as RepositoryOut;
      setRepositories((prev) => [...prev, repo].sort((a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime()));
      setRepositoryName("");
      setSelectedRepositoryId(repo.id);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        "Failed to create repository.";
      setRepositoryError(detail);
    } finally {
      setCreatingRepository(false);
    }
  }

  async function handleMoveDocument(documentId: string) {
    const nextRepositoryId = moveTargets[documentId] || null;
    try {
      const res = await documentsApi.moveToRepository(documentId, nextRepositoryId);
      const updated = res.data as DocumentOut;
      setDocuments((prev) => prev.map((doc) => (doc.id === documentId ? updated : doc)));
      setMoveTargets((prev) => ({ ...prev, [documentId]: updated.repository_id ?? "" }));
    } catch {
      alert("Failed to move course to the selected repository.");
    }
  }

  async function handleRemoveFromRepository(documentId: string) {
    try {
      const res = await documentsApi.moveToRepository(documentId, null);
      const updated = res.data as DocumentOut;
      setDocuments((prev) => prev.map((doc) => (doc.id === documentId ? updated : doc)));
      setMoveTargets((prev) => ({ ...prev, [documentId]: "" }));
    } catch {
      alert("Failed to remove course from the repository.");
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
    const target = documents.find((d) => d.id === id);
    const confirmed = window.confirm(
      `Delete "${target?.original_filename ?? "this document"}"? This action cannot be undone.`
    );
    if (!confirmed) return;

    try {
      await documentsApi.delete(id);
      setDocuments((prev) => prev.filter((d) => d.id !== id));
    } catch {
      alert("Failed to delete document.");
    }
  }

  const repositoryGroups = repositories.map((repo) => ({
    repo,
    documents: documents.filter((doc) => doc.repository_id === repo.id),
  }));
  const uncategorizedDocuments = documents.filter((doc) => !doc.repository_id);
  const inspectedRepository = repositories.find((repo) => repo.id === inspectedRepositoryId) ?? null;
  const inspectedDocuments = inspectedRepository
    ? documents.filter((doc) => doc.repository_id === inspectedRepository.id)
    : uncategorizedDocuments;

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <main className={cn(learningMainClass, "space-y-8")}>
      <LearningPageHeader
        title="My documents"
        description="Upload course PDFs, organize them into folders, and track ingestion status."
      />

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
                <p className="text-xs text-white/30 text-center">Your file is being queued — processing continues in background.</p>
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

        {/* Repository browser */}
        <div className="rounded-2xl border border-white/10 p-6 backdrop-blur-xl space-y-5" style={{ background: "rgba(255,255,255,0.04)" }}>
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-violet-500/30 to-indigo-500/30 border border-white/10 flex items-center justify-center shrink-0">
              <FolderOpen className="h-5 w-5 text-violet-300" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-white/80">Repositories</h2>
              <p className="text-xs text-white/35">Select a repository to view the courses inside it.</p>
            </div>
          </div>

          <div className="grid gap-5 lg:grid-cols-[280px_minmax(0,1fr)]">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <p className="text-xs uppercase tracking-[0.18em] text-white/30">Your repositories</p>
                <span className="text-xs text-white/35">{loadingRepositories ? "…" : repositories.length}</span>
              </div>
              <div className="space-y-2 max-h-[320px] overflow-y-auto pr-1">
                <button
                  type="button"
                  onClick={() => setInspectedRepositoryId("")}
                  className={`w-full rounded-xl border px-4 py-3 text-left transition-colors ${
                    inspectedRepositoryId === "" ? "border-indigo-400/50 bg-indigo-500/10" : "border-white/10 bg-white/5 hover:border-white/20"
                  }`}
                >
                  <p className="text-sm font-medium text-white">Unsorted courses</p>
                  <p className="text-xs text-white/35">{uncategorizedDocuments.length} course(s)</p>
                </button>
                {repositories.map((repo) => {
                  const count = documents.filter((doc) => doc.repository_id === repo.id).length;
                  return (
                    <button
                      key={repo.id}
                      type="button"
                      onClick={() => setInspectedRepositoryId(repo.id)}
                      className={`w-full rounded-xl border px-4 py-3 text-left transition-colors ${
                        inspectedRepositoryId === repo.id ? "border-indigo-400/50 bg-indigo-500/10" : "border-white/10 bg-white/5 hover:border-white/20"
                      }`}
                    >
                      <p className="text-sm font-medium text-white truncate">{repo.name}</p>
                      <p className="text-xs text-white/35">{count} course(s)</p>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="space-y-4 rounded-2xl border border-white/10 bg-black/15 p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-xs uppercase tracking-[0.18em] text-white/30">Selected repository</p>
                  <h3 className="text-lg font-semibold text-white">
                    {inspectedRepository ? inspectedRepository.name : "Unsorted courses"}
                  </h3>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    value={repositoryName}
                    onChange={(e) => setRepositoryName(e.target.value)}
                    placeholder="New repository name"
                    className="w-48 rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-white/25 outline-none focus:border-indigo-400/60"
                  />
                  <button
                    type="button"
                    onClick={handleCreateRepository}
                    disabled={creatingRepository || !repositoryName.trim()}
                    className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 to-violet-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
                  >
                    <FolderPlus className="h-4 w-4" />
                    Create
                  </button>
                </div>
              </div>

              <div className="grid gap-3 md:grid-cols-[1fr_auto]">
                <select
                  value={selectedRepositoryId}
                  onChange={(e) => setSelectedRepositoryId(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-[#0c1020] px-4 py-3 text-sm text-white outline-none focus:border-indigo-400/60"
                >
                  <option value="">Upload to no repository</option>
                  {repositories.map((repo) => (
                    <option key={repo.id} value={repo.id}>{repo.name}</option>
                  ))}
                </select>
                <div className="text-xs text-white/35 md:justify-self-end md:self-center">
                  {loadingRepositories ? "Loading repositories…" : `${repositories.length} repository(s)`}
                </div>
              </div>

              {repositoryError && (
                <p className="text-xs text-violet-300/80">{repositoryError}</p>
              )}

              <div className="space-y-3">
                {inspectedDocuments.length > 0 ? (
                  inspectedDocuments.map((doc) => (
                    <div key={doc.id} className="rounded-xl border border-white/10 bg-white/5 p-3 flex items-center gap-3">
                      <div className="h-9 w-9 rounded-lg bg-white/5 border border-white/10 flex items-center justify-center shrink-0">
                        <FileText className="h-4 w-4 text-indigo-300" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <p className="text-sm font-medium text-white truncate">{doc.original_filename}</p>
                        <p className="text-xs text-white/35">
                          {formatBytes(doc.file_size)} · {doc.page_count} pages · {doc.status}
                        </p>
                      </div>
                      {doc.repository_id && (
                        <button
                          type="button"
                          onClick={() => handleRemoveFromRepository(doc.id)}
                          className="rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-xs font-medium text-white/70 hover:text-white hover:border-violet-400/40 transition-colors"
                        >
                          Remove
                        </button>
                      )}
                    </div>
                  ))
                ) : (
                  <div className="rounded-xl border border-dashed border-white/10 bg-white/5 p-6 text-center text-sm text-white/35">
                    No courses in this repository yet.
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Upload result */}
        {result && (
          <div className="flex items-start gap-3 p-4 rounded-xl border border-teal-500/30 text-teal-300" style={{ background: "rgba(20,184,166,0.08)" }}>
            <CheckCircle2 className="h-5 w-5 mt-0.5 shrink-0" />
            <div>
              <p className="font-medium text-sm">{result.message}</p>
              <ul className="mt-1 text-xs space-y-0.5 text-teal-400/80">
                {result.page_count > 0 && <li>Pages extracted: <strong>{result.page_count}</strong></li>}
                {result.chunk_count > 0 && <li>Chunks created: <strong>{result.chunk_count}</strong></li>}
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
                      {formatBytes(doc.file_size)} · {doc.page_count} pages · {formatDateYmd(doc.created_at)}
                    </p>
                    <p className="text-[11px] text-white/40 mt-1 flex items-center gap-1">
                      <FolderOpen className="h-3 w-3" />
                      {doc.repository_name ?? "No repository"}
                    </p>
                    {doc.status === "error" && doc.error_message && (
                      <p className="text-[11px] text-violet-300/80 mt-1 truncate" title={doc.error_message}>
                        {doc.error_message}
                      </p>
                    )}
                  </div>
                  <div className="flex flex-col items-end gap-2 min-w-[210px]">
                    {statusBadge(doc.status)}
                    <div className="flex items-center gap-2 w-full">
                      <select
                        value={moveTargets[doc.id] ?? ""}
                        onChange={(e) => setMoveTargets((prev) => ({ ...prev, [doc.id]: e.target.value }))}
                        className="flex-1 rounded-lg border border-white/10 bg-[#0c1020] px-3 py-2 text-xs text-white outline-none"
                      >
                        <option value="">No repository</option>
                        {repositories.map((repo) => (
                          <option key={repo.id} value={repo.id}>{repo.name}</option>
                        ))}
                      </select>
                      <button
                        type="button"
                        onClick={() => handleMoveDocument(doc.id)}
                        className="inline-flex items-center justify-center rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-white/70 hover:text-white hover:border-indigo-400/40 transition-colors"
                        title="Move course"
                      >
                        <MoveRight className="h-4 w-4" />
                      </button>
                      <button
                        className="text-white/30 hover:text-violet-400 transition-colors shrink-0 p-1"
                        onClick={() => handleDelete(doc.id)}
                        title="Delete course"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
    </main>
  );
}
