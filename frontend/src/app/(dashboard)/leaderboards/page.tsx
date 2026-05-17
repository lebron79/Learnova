"use client";

import { LearningPageHeader, learningMainClass } from "@/components/learning-shell";
import { cn } from "@/lib/utils";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import axios from "axios";
import Cookies from "js-cookie";
import {
  ArrowLeft,
  BrainCircuit,
  Loader2,
  RefreshCw,
  Trophy,
} from "lucide-react";
import { studyPanelClass, studySecondaryButtonClass } from "@/components/study-shell";
import { leaderboardsApi } from "@/lib/api";
import {
  CanonicalTopicListResponse,
  CanonicalTopicPublic,
  TopicLeaderboardResponse,
} from "@/types";

function formatApiError(err: unknown, fallback: string): string {
  if (axios.isAxiosError(err)) {
    const d = err.response?.data as { detail?: unknown } | undefined;
    if (typeof d?.detail === "string") return d.detail;
    if (Array.isArray(d?.detail)) {
      const parts = d.detail.map((e: { msg?: string }) => e.msg).filter(Boolean);
      if (parts.length) return parts.join("; ");
    }
    if (err.response?.status === 404) {
      return "That API path was not found (404). Restart the backend from the project’s `backend` folder so OpenAPI includes `/performance/leaderboard-topics` and related routes.";
    }
  }
  return fallback;
}

export default function LeaderboardsPage() {
  const router = useRouter();
  const [topicsRes, setTopicsRes] = useState<CanonicalTopicListResponse | null>(null);
  const [selectedSlug, setSelectedSlug] = useState<string>("");
  const [board, setBoard] = useState<TopicLeaderboardResponse | null>(null);
  const [loadingTopics, setLoadingTopics] = useState(true);
  const [loadingBoard, setLoadingBoard] = useState(false);
  const [remapping, setRemapping] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [remapMsg, setRemapMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!Cookies.get("access_token")) {
      router.push("/login");
      return;
    }
    leaderboardsApi
      .listTopics()
      .then((r) => {
        setTopicsRes(r.data);
        if (r.data.topics.length > 0) setSelectedSlug(r.data.topics[0].slug);
      })
      .catch((e) => setError(formatApiError(e, "Failed to load topics.")))
      .finally(() => setLoadingTopics(false));
  }, [router]);

  useEffect(() => {
    if (!selectedSlug) {
      setBoard(null);
      return;
    }
    setLoadingBoard(true);
    setError(null);
    leaderboardsApi
      .topicLeaderboard(selectedSlug)
      .then((r) => setBoard(r.data))
      .catch((e) => setError(formatApiError(e, "Failed to load leaderboard.")))
      .finally(() => setLoadingBoard(false));
  }, [selectedSlug]);

  async function handleRemap() {
    setRemapping(true);
    setRemapMsg(null);
    setError(null);
    try {
      const { data } = await leaderboardsApi.remapMyConcepts();
      setRemapMsg(
        `Remapped ${data.documents_processed} document(s); ${data.concepts_linked} concept link(s) to canonical topics.`,
      );
      let slugForBoard = selectedSlug;
      try {
        const tr = await leaderboardsApi.listTopics();
        setTopicsRes(tr.data);
        if (tr.data.topics.length > 0) {
          const still = tr.data.topics.some((t) => t.slug === selectedSlug);
          if (!still) {
            slugForBoard = tr.data.topics[0].slug;
            setSelectedSlug(slugForBoard);
          }
        }
      } catch {
        /* topics already loaded */
      }
      if (slugForBoard) {
        const r = await leaderboardsApi.topicLeaderboard(slugForBoard);
        setBoard(r.data);
      }
    } catch (e) {
      setError(formatApiError(e, "Remap failed. Is sentence-transformers installed and the embedding model reachable?"));
    } finally {
      setRemapping(false);
    }
  }

  return (
    <div className={cn(learningMainClass, "space-y-6")}>
        <button
          type="button"
          onClick={() => router.push("/dashboard")}
          className="flex items-center gap-2 text-study-cream-muted hover:text-study-sage text-sm transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          Dashboard
        </button>

        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
          <div>
            <h1 className="text-2xl font-study-display font-bold text-study-cream flex items-center gap-2">
              <Trophy className="w-6 h-6 text-study-amber" />
              Topic leaderboards
            </h1>
            <p className="text-study-cream-muted text-sm mt-1 max-w-xl">
              Rankings use your exam results only for questions linked to concepts that match a{" "}
              <span className="text-study-cream">canonical topic</span> (embedding similarity ≥ threshold).
              Different PDFs can still compete on the same topic when the match is strong enough.
            </p>
          </div>
          <button
            type="button"
            onClick={handleRemap}
            disabled={remapping}
            className={cn(studySecondaryButtonClass(), "shrink-0 font-semibold disabled:opacity-50")}
          >
            {remapping ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
            Remap my concepts
          </button>
        </div>

        {topicsRes && (
          <p className="text-xs text-study-cream-muted">
            Match threshold: {(topicsRes.match_threshold * 100).toFixed(0)}% cosine similarity (normalized embeddings).
          </p>
        )}

        {remapMsg && (
          <div className="rounded-xl border border-study-sage/35 bg-study-sage/10 px-4 py-3 text-sm text-study-sage">
            {remapMsg}
          </div>
        )}

        {error && (
          <div className="rounded-xl border border-red-500/30 px-4 py-3 text-sm text-red-200" style={{ background: "rgba(239,68,68,0.08)" }}>
            {error}
          </div>
        )}

        {loadingTopics ? (
          <div className="flex items-center gap-2 text-study-cream-muted">
            <Loader2 className="w-4 h-4 animate-spin" /> Loading topics…
          </div>
        ) : topicsRes && topicsRes.topics.length > 0 ? (
          <div className="space-y-4">
            <label className="block text-sm text-study-cream-muted">Canonical topic</label>
            <select
              value={selectedSlug}
              onChange={(e) => setSelectedSlug(e.target.value)}
              className="study-native-select w-full"
            >
              {topicsRes.topics.map((t: CanonicalTopicPublic) => (
                <option key={t.id} value={t.slug} className="bg-slate-950 text-slate-100">
                  {t.title}
                </option>
              ))}
            </select>

            {loadingBoard ? (
              <div className="flex items-center gap-2 text-study-cream-muted py-8">
                <Loader2 className="w-4 h-4 animate-spin" /> Loading rankings…
              </div>
            ) : board ? (
              <div className={cn("overflow-hidden", studyPanelClass())}>
                <div className="px-4 py-3 border-b border-study-border flex items-center gap-2">
                  <BrainCircuit className="w-4 h-4 text-study-sage" />
                  <span className="font-medium text-study-cream font-study-display">{board.topic.title}</span>
                </div>
                {board.entries.length === 0 ? (
                  <p className="px-4 py-8 text-center text-sm text-study-cream-muted">
                    No graded exam attempts yet for this topic. Take an exam whose questions are tagged with concepts
                    that map to “{board.topic.title}”, then return here.
                  </p>
                ) : (
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-left text-study-cream-muted border-b border-study-border">
                        <th className="px-4 py-2 font-medium">#</th>
                        <th className="px-4 py-2 font-medium">Student</th>
                        <th className="px-4 py-2 font-medium text-right">Best %</th>
                        <th className="px-4 py-2 font-medium text-right">Attempts</th>
                      </tr>
                    </thead>
                    <tbody>
                      {board.entries.map((row, i) => (
                        <tr key={row.user_id} className="border-b border-study-border/50 text-study-cream">
                          <td className="px-4 py-2.5 text-study-cream-muted">{i + 1}</td>
                          <td className="px-4 py-2.5">{row.username}</td>
                          <td className="px-4 py-2.5 text-right font-mono text-study-sage">{row.best_percentage}%</td>
                          <td className="px-4 py-2.5 text-right text-study-cream-muted">{row.attempts_count}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            ) : null}
          </div>
        ) : (
          <p className="text-study-cream-muted text-sm">No canonical topics configured.</p>
        )}
    </div>
  );
}
