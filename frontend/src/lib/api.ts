import axios from "axios";
import Cookies from "js-cookie";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export const BASE_URL = API_URL;

export const api = axios.create({
  baseURL: `${API_URL}/api/v1`,
  headers: { "Content-Type": "application/json" },
});

// Attach access token to every request
api.interceptors.request.use((config) => {
  const token = Cookies.get("access_token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Auto-refresh on 401
api.interceptors.response.use(
  (res) => res,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original._retry) {
      original._retry = true;
      const refreshToken = Cookies.get("refresh_token");
      if (refreshToken) {
        try {
          const { data } = await axios.post(`${API_URL}/api/v1/auth/refresh`, {
            refresh_token: refreshToken,
          });
          Cookies.set("access_token", data.access_token, { expires: 1 });
          Cookies.set("refresh_token", data.refresh_token, { expires: 7 });
          original.headers.Authorization = `Bearer ${data.access_token}`;
          return api(original);
        } catch {
          Cookies.remove("access_token");
          Cookies.remove("refresh_token");
          window.location.href = "/login";
        }
      }
    }
    return Promise.reject(error);
  }
);

// ── Auth ───────────────────────────────────────────────────────────────────────
export const authApi = {
  register: (data: { email: string; username: string; password: string; full_name?: string }) =>
    api.post("/auth/register", data),

  login: (data: { email: string; password: string }) =>
    api.post<{ access_token: string; refresh_token: string; token_type: string }>("/auth/login", data),

  me: () => api.get("/auth/me"),

  updateProfile: (data: {
    full_name?: string | null;
    age?: number | null;
    specialite?: string | null;
    study_level?: string | null;
    avatar_url?: string | null;
  }) => api.patch("/auth/me", data),
};

// ── Documents ──────────────────────────────────────────────────────────────────
export const documentsApi = {
  upload: (file: File, repositoryId?: string | null) => {
    const form = new FormData();
    form.append("file", file);
    if (repositoryId) form.append("repository_id", repositoryId);
    return api.post("/documents/upload", form, {
      headers: { "Content-Type": undefined },
    });
  },

  list: () => api.get("/documents/"),

  get: (id: string) => api.get(`/documents/${id}`),

  delete: (id: string) => api.delete(`/documents/${id}`),

  moveToRepository: (documentId: string, repositoryId?: string | null) => {
    const form = new FormData();
    if (repositoryId) form.append("repository_id", repositoryId);
    return api.patch(`/documents/${documentId}/repository`, form, {
      headers: { "Content-Type": undefined },
    });
  },
};

export const repositoriesApi = {
  list: () => api.get<import("@/types").RepositoryOut[]>("/repositories/"),
  create: (data: { name: string }) => api.post<import("@/types").RepositoryOut>("/repositories/", data),
  update: (repositoryId: string, data: { name: string }) =>
    api.patch<import("@/types").RepositoryOut>(`/repositories/${repositoryId}`, data),
  delete: (repositoryId: string) => api.delete(`/repositories/${repositoryId}`),
};

// ── Search ─────────────────────────────────────────────────────────────────────
export const searchApi = {
  search: (params: {
    query: string;
    top_k?: number;
    document_ids?: string[];
    rerank?: boolean;
  }) => api.post("/search/", params),

  status: () => api.get("/search/status"),
};

// ── Concepts (Phase 5) ────────────────────────────────────────────────────────
export const conceptsApi = {
  /** Trigger LLM extraction (non-streaming). */
  extract: (documentId: string) =>
    api.post(`/concepts/extract/${documentId}`),

  /** Streaming SSE extraction — calls onProgress({done,total,raw}) and resolves with the done event. */
  extractStream: async (
    documentId: string,
    onProgress: (done: number, total: number, raw: number) => void,
  ) => {
    const token = Cookies.get("access_token");
    const resp = await fetch(
      `${API_URL}/api/v1/concepts/extract-stream/${documentId}`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: "text/event-stream",
        },
      },
    );
    if (!resp.ok || !resp.body) {
      // Try to read the FastAPI error detail from the response body
      let detail = `HTTP ${resp.status}`;
      try {
        const errBody = await resp.json();
        if (errBody?.detail) detail = errBody.detail;
      } catch { /* ignore */ }
      throw new Error(detail);
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";
    let doneEvent: Record<string, unknown> | null = null;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const lines = buf.split("\n");
      buf = lines.pop() ?? "";
      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        try {
          const evt = JSON.parse(line.slice(6));
          if (evt.type === "progress") onProgress(evt.done, evt.total, evt.raw);
          if (evt.type === "done") doneEvent = evt;
        } catch { /* ignore */ }
      }
    }
    return doneEvent;
  },

  /** List all concepts with edges + evidence for a document. */
  listByDocument: (documentId: string, params?: { language?: string }) =>
    api.get(`/concepts/document/${documentId}`, { params }),

  /** Full graph JSON (nodes + edges) for a document. */
  getGraph: (documentId: string, params?: { language?: string }) =>
    api.get(`/concepts/graph/${documentId}`, { params }),

  /** Single concept by id. */
  get: (conceptId: string) =>
    api.get(`/concepts/${conceptId}`),

  /** Delete a concept. */
  delete: (conceptId: string) =>
    api.delete(`/concepts/${conceptId}`),
};

// ── Study Materials (Phase 6) ──────────────────────────────────────────────
export const studyApi = {
  /** Generate summaries, flashcards and questions for a document (re-runnable). */
  generate: (documentId: string) =>
    api.post(`/study/generate/${documentId}`),
  /** Re-generate flashcards only — keeps summaries and questions intact. */
  generateFlashcardsOnly: (documentId: string) =>
    api.post(`/study/generate/flashcards-only/${documentId}`),

  /** Get chapter summaries for a document. */
  summaries: (documentId: string, params?: { language?: string }) =>
    api.get(`/study/summaries/${documentId}`, { params }),

  /** Get flashcards. Optional filters: difficulty, concept_id. */
  flashcards: (
    documentId: string,
    params?: { difficulty?: string; concept_id?: string },
  ) => api.get(`/study/flashcards/${documentId}`, { params }),

  flashcardProgress: (documentId: string, params?: { difficulty?: string }) =>
    api.get<import("@/types").FlashcardProgressOut>(
      `/study/flashcards/progress/${documentId}`,
      { params },
    ),

  upsertFlashcardProgress: (
    documentId: string,
    data: { difficulty_key: string; current_index: number; deck_total?: number | null },
  ) =>
    api.put<import("@/types").FlashcardProgressOut>(
      `/study/flashcards/progress/${documentId}`,
      data,
    ),

  /** Get questions. Optional filters: difficulty, question_type, concept_id. */
  questions: (
    documentId: string,
    params?: { difficulty?: string; question_type?: string; concept_id?: string },
  ) => api.get(`/study/questions/${documentId}`, { params }),

  /** Delete all study materials for a document. */
  deleteAll: (documentId: string) =>
    api.delete(`/study/${documentId}`),
};

// ── Exam Engine (Phase 7) ──────────────────────────────────────────────────
export const examsApi = {
  /** Generate an exam from the question bank using difficulty blueprint. */
  generate: (data: import("@/types").ExamCreate) =>
    api.post<import("@/types").ExamGenerateResponse>("/exams/generate", data),

  /** List all exams for the current user. */
  list: () =>
    api.get<import("@/types").ExamListResponse>("/exams/"),

  /** Get a single exam with questions (answers hidden). */
  get: (examId: string) =>
    api.get<import("@/types").ExamDetail>(`/exams/${examId}`),

  /** Delete an exam. */
  delete: (examId: string) =>
    api.delete(`/exams/${examId}`),

  /** Start a new attempt for an exam. */
  startAttempt: (examId: string) =>
    api.post<import("@/types").AttemptOut>(`/exams/${examId}/attempts`),

  /** List all attempts for an exam. */
  listAttempts: (examId: string) =>
    api.get<import("@/types").AttemptOut[]>(`/exams/${examId}/attempts`),

  /** Get attempt detail (with review if submitted). */
  getAttempt: (examId: string, attemptId: string) =>
    api.get<import("@/types").AttemptResult>(`/exams/${examId}/attempts/${attemptId}`),

  /** Submit answers and receive auto-graded results. */
  submitAttempt: (examId: string, attemptId: string, answers: import("@/types").AnswerItem[]) =>
    api.post<import("@/types").AttemptResult>(
      `/exams/${examId}/attempts/${attemptId}/submit`,
      { answers },
      { timeout: 120_000 },
    ),

  /** Get all submitted attempts across all exams (history). */
  history: () =>
    api.get<import("@/types").AttemptHistoryResponse>("/exams/history"),

  /** Analyse short-answer knowledge gaps for a graded attempt (single LLM call). */
  gapAnalysis: (examId: string, attemptId: string) =>
    api.post<import("@/types").GapAnalysisResponse>(
      `/exams/${examId}/attempts/${attemptId}/gap-analysis`,
    ),
};

// ── Performance & Leaderboards ────────────────────────────────────────────────
export const performanceApi = {
  overview: () =>
    api.get<import("@/types").StudentPerformanceOverview>("/performance/overview"),
};

export const leaderboardsApi = {
  listTopics: () =>
    api.get<import("@/types").CanonicalTopicListResponse>("/performance/leaderboard-topics"),

  topicLeaderboard: (slug: string) =>
    api.get<import("@/types").TopicLeaderboardResponse>(`/performance/leaderboard-topics/${slug}`),

  remapMyConcepts: () =>
    api.post("/performance/remap-my-concepts"),
};

// ── Admin Quality ─────────────────────────────────────────────────────────────
export const adminApi = {
  bootstrapAdmin: () => api.post<import("@/types").User>("/auth/bootstrap-admin"),

  listFlashcardsForReview: (params?: {
    document_id?: string;
    reviewed?: boolean;
    limit?: number;
    offset?: number;
  }) => api.get<import("@/types").AdminFlashcardReviewListResponse>("/admin/flashcards", { params }),

  reviewFlashcard: (
    flashcardId: string,
    data: {
      points_awarded: number;
      max_points: number;
      is_correct: boolean;
      feedback?: string | null;
    },
  ) => api.post<import("@/types").AdminFlashcardReviewItem>(`/admin/flashcards/${flashcardId}/review`, data),

  autoReviewFlashcard: (
    flashcardId: string,
    data?: { max_points?: number },
  ) => api.post<import("@/types").AdminFlashcardReviewItem>(`/admin/flashcards/${flashcardId}/auto-review`, data ?? {}),

  autoReviewDocument: (
    documentId: string,
    data?: { max_points?: number; only_pending?: boolean },
  ) => api.post<import("@/types").AutoReviewDocumentResponse>(`/admin/documents/${documentId}/auto-review`, data ?? {}),

  metrics: (params?: { document_id?: string }) =>
    api.get<import("@/types").AdminFlashcardMetricsResponse>("/admin/metrics/flashcards", { params }),

  monitoringOverview: () =>
    api.get<import("@/types").MonitoringOverviewResponse>("/admin/monitoring/overview"),

  monitoringUsers: (params?: { limit?: number; offset?: number }) =>
    api.get<import("@/types").AdminUserUsageListResponse>("/admin/monitoring/users", { params }),

  figureExtractionDiagnostics: () =>
    api.get<import("@/types").FigureExtractionDiagnosticsResponse>("/admin/monitoring/figures"),

  listQuestions: (params: {
    document_id: string;
    question_type?: string;
    limit?: number;
    offset?: number;
  }) => api.get<import("@/types").AdminQuestionListResponse>("/admin/questions", { params }),

  updateQuestionGrading: (
    questionId: string,
    data: { grading_aliases: string[]; grading_verified: boolean },
  ) => api.patch<import("@/types").AdminQuestionItem>(`/admin/questions/${questionId}`, data),

  previewQuestionGrading: (questionId: string, data: { sample_student_answer: string }) =>
    api.post<import("@/types").QuestionGradingPreviewOut>(
      `/admin/questions/${questionId}/grading-preview`,
      data,
    ),

  getGradingModel: () => api.get<import("@/types").GradingModelConfig>("/admin/grading-model"),

  updateGradingModel: (data: {
    borderline_low?: number;
    full_credit?: number;
    cross_encoder_enabled?: boolean;
    cross_encoder_weight?: number;
  }) => api.put<import("@/types").GradingModelConfig>("/admin/grading-model", data),
};
