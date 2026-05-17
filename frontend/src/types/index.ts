export interface User {
  id: string;
  email: string;
  username: string;
  full_name: string | null;
  age: number | null;
  specialite: string | null;
  study_level: string | null;
  avatar_url: string | null;
  is_active: boolean;
  is_verified: boolean;
  is_superuser: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface ApiError {
  detail: string;
}

// ── Documents ──────────────────────────────────────────────────────────────────

export type DocumentStatus = "pending" | "processing" | "ready" | "error";

export interface DocumentOut {
  id: string;
  repository_id: string | null;
  repository_name: string | null;
  filename: string;
  original_filename: string;
  file_size: number;
  page_count: number;
  status: DocumentStatus;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChunkOut {
  id: string;
  chunk_index: number;
  content: string;
  page_start: number;
  page_end: number;
  token_count: number;
  heading: string | null;
  chunk_type: "text" | "ocr" | "figure";
}

export interface FigureOut {
  id: string;
  page_number: number;
  figure_index: number;
  image_path: string;
  width: number;
  height: number;
  ocr_text: string | null;
}

export interface DocumentDetail extends DocumentOut {
  chunks: ChunkOut[];
}

export interface IngestionResult {
  document: DocumentOut;
  chunk_count: number;
  page_count: number;
  ocr_page_count: number;
  figure_count: number;
  embedded_count: number;
  message: string;
}

export interface RepositoryOut {
  id: string;
  user_id: string;
  name: string;
  created_at: string;
  updated_at: string;
}

// ── Search ──────────────────────────────────────────────────────────────

export interface SearchQuery {
  query: string;
  top_k?: number;
  document_ids?: string[];
  rerank?: boolean;
}

export interface SearchResultItem {
  chunk_id: string;
  document_id: string;
  original_filename: string;
  content: string;
  page_start: number;
  page_end: number;
  heading: string | null;
  chunk_type: "text" | "ocr" | "figure";
  score: number;
}

export interface SearchResponse {
  query: string;
  total: number;
  results: SearchResultItem[];
}

// ── Knowledge Graph (Phase 5) ──────────────────────────────────────────────

export type EdgeType = "part_of" | "related_to";

export interface ChunkLinkOut {
  chunk_id: string;
  evidence: string | null;
}

export interface EdgeOut {
  id: string;
  source_id: string;
  target_id: string;
  edge_type: EdgeType;
  weight: number;
  source_name: string;
  target_name: string;
}

export interface ConceptOut {
  id: string;
  document_id: string;
  name: string;
  description: string | null;
  created_at: string;
}

export interface ConceptDetail extends ConceptOut {
  source_edges: EdgeOut[];
  chunk_links: ChunkLinkOut[];
}

export interface ConceptNode {
  id: string;
  name: string;
  description: string | null;
}

export interface ConceptGraphEdge {
  source: string;
  target: string;
  edge_type: EdgeType;
  weight: number;
}

export interface ConceptGraph {
  document_id: string;
  nodes: ConceptNode[];
  edges: ConceptGraphEdge[];
  node_count: number;
  edge_count: number;
}

export interface ExtractionResponse {
  document_id: string;
  concepts_created: number;
  edges_created: number;
  evidence_links_created: number;
  message: string;
}

// ── Study Materials (Phase 6) ────────────────────────────────────────────

export type Difficulty = "easy" | "medium" | "hard";
export type QuestionType = "mcq" | "short_answer";

export interface SummaryOut {
  id: string;
  document_id: string;
  chapter_index: number;
  chapter_title: string | null;
  content: string;
  key_points: string[];
  model_used: string;
  created_at: string;
}

export interface ChartDataPoint {
  x: number | string;
  y: number;
}

export interface ChartDataset {
  label: string;
  data: ChartDataPoint[];
}

export interface ChartData {
  chart_type: "line" | "bar" | "scatter";
  title: string;
  x_label: string;
  y_label: string;
  datasets: ChartDataset[];
}

export interface FlashcardFigureData {
  math_content: string[];        // LaTeX expressions (e.g. "$y = mx + b$")
  figure_description: string;   // describes a graph/chart/curve if present
  chart_data?: ChartData | null; // structured data to render the chart
  figure_ids?: string[];         // IDs of real extracted figures from the PDF
}

export interface FlashcardOut {
  id: string;
  document_id: string;
  concept_id: string | null;
  front: string;
  back: string;
  difficulty: Difficulty;
  figure_data: FlashcardFigureData | null;
  created_at: string;
}

export interface QuestionOut {
  id: string;
  document_id: string;
  concept_id: string | null;
  stem: string;
  question_type: QuestionType;
  options: Record<string, string> | null;  // {"A":"...","B":"...",...} | null
  answer: string;
  explanation: string;
  difficulty: Difficulty;
  citations: string[];
  created_at: string;
}

export interface GenerationResponse {
  document_id: string;
  summaries_created: number;
  flashcards_created: number;
  questions_created: number;
  model_used: string;
  message: string;
}

export interface SummaryListResponse {
  document_id: string;
  total: number;
  summaries: SummaryOut[];
}

export interface FlashcardListResponse {
  document_id: string;
  total: number;
  flashcards: FlashcardOut[];
}

export interface FlashcardProgressOut {
  document_id: string;
  difficulty_key: string;
  current_index: number;
  deck_total: number | null;
  updated_at: string | null;
}

export interface QuestionListResponse {
  document_id: string;
  total: number;
  questions: QuestionOut[];
}

// ── Admin Quality Metrics ─────────────────────────────────────────────────────

export interface AdminFlashcardReviewItem {
  review_id: string | null;
  flashcard_id: string;
  document_id: string;
  document_name: string;
  concept_id: string | null;
  difficulty: Difficulty;
  front: string;
  back: string;
  points_awarded: number | null;
  max_points: number | null;
  is_correct: boolean | null;
  feedback: string | null;
  reviewed_at: string | null;
}

export interface AdminFlashcardReviewListResponse {
  total: number;
  items: AdminFlashcardReviewItem[];
}

export interface DifficultyMetric {
  difficulty: Difficulty | string;
  reviewed_count: number;
  correct_count: number;
  accuracy: number;
  avg_points: number;
}

export interface DocumentMetric {
  document_id: string;
  document_name: string;
  reviewed_count: number;
  correct_count: number;
  accuracy: number;
  avg_points: number;
}

export interface DailyMetric {
  day: string;
  reviewed_count: number;
  correct_count: number;
  accuracy: number;
  avg_points: number;
}

export interface AdminFlashcardMetricsResponse {
  total_flashcards: number;
  reviewed_flashcards: number;
  pending_flashcards: number;
  total_reviews: number;
  correct_reviews: number;
  accuracy: number;
  avg_points: number;
  avg_points_percent: number;
  difficulty_breakdown: DifficultyMetric[];
  document_breakdown: DocumentMetric[];
  daily_breakdown: DailyMetric[];
}

/** Admin monitoring — LLM usage (study-generation paths; extend instrumentation for full coverage) */
export interface DailyTokenMetric {
  day: string;
  calls: number;
  total_tokens: number;
}

export interface MonitoringOverviewResponse {
  total_users: number;
  active_users: number;
  total_llm_calls: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_tokens: number;
  tokens_last_30_days: number;
  calls_last_30_days: number;
  by_operation: Record<string, number>;
  daily_tokens: DailyTokenMetric[];
}

export interface AdminUserUsageRow {
  user_id: string;
  email: string;
  username: string;
  is_active: boolean;
  created_at: string;
  llm_calls_total: number;
  llm_tokens_total: number;
}

export interface AdminUserUsageListResponse {
  total_users: number;
  offset: number;
  limit: number;
  items: AdminUserUsageRow[];
}

export interface FigureExtractionOverview {
  total_documents: number;
  documents_ready: number;
  documents_processing: number;
  documents_error: number;
  documents_ready_zero_figures: number;
  total_figures: number;
  total_figure_chunks: number;
  figures_with_ocr: number;
  figures_without_ocr: number;
  figures_missing_image_path: number;
  figures_file_missing_on_disk: number;
}

export interface AdminDocumentFigureRow {
  document_id: string;
  original_filename: string;
  owner_email: string;
  status: string;
  page_count: number;
  figure_count: number;
  figure_chunk_count: number;
  figures_with_ocr: number;
  figures_without_ocr: number;
  figures_missing_image_path: number;
  figures_file_missing_on_disk: number;
  health: string;
  diagnostic_hint: string;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}

export interface FigurePipelineStatus {
  ocr_engine: string;
  ocr_ready: boolean;
  paddleocr_installed: boolean;
  pytesseract_installed: boolean;
  tesseract_binary: boolean | null;
  surya_importable: boolean;
  surya_layout_enabled: boolean;
  bitmap_fallback: boolean;
  notes: string[];
}

export interface FigureExtractionDiagnosticsResponse {
  pipeline: FigurePipelineStatus;
  overview: FigureExtractionOverview;
  documents: AdminDocumentFigureRow[];
}

export interface AutoReviewDocumentResponse {
  document_id: string;
  total_flashcards: number;
  processed: number;
  skipped: number;
  failed: number;
}

export interface AdminQuestionItem {
  id: string;
  document_id: string;
  document_name: string;
  concept_id: string | null;
  stem: string;
  question_type: QuestionType;
  options: Record<string, string> | null;
  answer: string;
  explanation: string;
  difficulty: Difficulty;
  citations: string[];
  grading_aliases: string[];
  grading_verified: boolean;
  created_at: string;
}

export interface AdminQuestionListResponse {
  total: number;
  items: AdminQuestionItem[];
}

export interface SimilarityDetailRow {
  role: string;
  reference_excerpt: string;
  cosine_similarity: number;
  cross_encoder_similarity?: number | null;
}

export interface GradingModelConfig {
  model_version: string;
  borderline_low: number;
  full_credit: number;
  cross_encoder_enabled: boolean;
  cross_encoder_weight: number;
  embedding_model: string;
  reranker_model: string;
  updated_at?: string | null;
}

export interface QuestionGradingPreviewOut {
  sample_student_answer: string;
  best_cosine_similarity: number;
  best_combined_similarity?: number | null;
  best_cross_encoder_similarity?: number | null;
  grading_model_version?: string | null;
  points_if_graded_now: number;
  thresholds: Record<string, number | string>;
  per_reference: SimilarityDetailRow[];
  notes: string[];
}

// ── Exam Engine (Phase 7) ─────────────────────────────────────────────────────

export type ExamStatus = "draft" | "ready";
export type AttemptStatus = "in_progress" | "submitted" | "graded";
export type GradingMethod = "exact_match" | "embedding" | "hybrid" | "llm_judge";

// Phase 8 — per-question grading result
export interface QuestionGradingResult {
  correct: boolean;
  score: number;
  max_score: number;
  grading_method: GradingMethod;
  similarity: number | null;  // cosine similarity for short_answer; null for MCQ
}

// Phase 8 — per-concept aggregate score
export interface ConceptScore {
  score: number;
  total: number;
  percentage: number;
}

export interface ExamQuestionOut {
  id: string;
  question_id: string;
  position: number;
  stem: string;
  question_type: QuestionType;
  options: Record<string, string> | null;
  difficulty: Difficulty;
  concept_id?: string | null;
  concept_name?: string | null;
  source_document_id?: string | null;
  source_document_name?: string | null;
}

export interface ExamQuestionReview extends ExamQuestionOut {
  answer: string;
  explanation: string;
  citations: string[];
}

export interface ExamOut {
  id: string;
  document_id: string;
  title: string;
  description: string | null;
  total_questions: number;
  time_limit_minutes: number | null;
  status: ExamStatus;
  created_at: string;
}

export interface ExamDetail extends ExamOut {
  questions: ExamQuestionOut[];
}

export interface ExamListResponse {
  total: number;
  exams: ExamOut[];
}

export interface ExamCreate {
  document_id?: string;
  document_ids?: string[];
  repository_id?: string;
  title: string;
  description?: string;
  total_questions?: number;
  time_limit_minutes?: number | null;
  easy_fraction?: number;
  medium_fraction?: number;
  hard_fraction?: number;
  concept_ids?: string[];
  /** With concept_ids: share of questions from other topics (hard-biased). */
  trick_question_fraction?: number;
  /** Question IDs to omit (e.g. from the attempt just finished). */
  exclude_question_ids?: string[];
}

export interface ExamGenerateResponse {
  exam: ExamDetail;
  message: string;
}

export interface AnswerItem {
  question_id: string;
  answer: string;
}

export interface AttemptOut {
  id: string;
  exam_id: string;
  user_id: string;
  status: AttemptStatus;
  score: number | null;
  total: number | null;
  started_at: string;
  submitted_at: string | null;
  answers: Record<string, string>;
  // Phase 8 grading detail
  per_question_results: Record<string, QuestionGradingResult>;
  per_concept_scores: Record<string, ConceptScore>;
}

export interface AttemptResult extends AttemptOut {
  questions: ExamQuestionReview[];
  percentage: number | null;
}

export interface AttemptHistoryItem {
  id: string;
  exam_id: string;
  user_id: string;
  status: AttemptStatus;
  score: number | null;
  total: number | null;
  started_at: string;
  submitted_at: string | null;
  percentage: number | null;
  exam_title: string;
  exam_description: string | null;
  document_id: string;
}

export interface AttemptHistoryResponse {
  total: number;
  attempts: AttemptHistoryItem[];

}

// ── Gap Analysis ─────────────────────────────────────────────────────────────

export interface QuestionGapItem {
  question_id: string;
  stem: string;
  student_answer: string;
  expected_answer: string;
  similarity: number | null;
  score: number;
  covered_keywords: string[];
  missing_keywords: string[];
  gap_explanation: string;
}

export interface ConceptGapAnalysis {
  concept_id: string;
  concept_name: string | null;
  percentage: number;
  questions: QuestionGapItem[];
}

export interface GapAnalysisResponse {
  attempt_id: string;
  weak_concepts: ConceptGapAnalysis[];
  total_short_answer_missed: number;
}

// ── Leaderboards / canonical topics ────────────────────────────────────────────

export interface CanonicalTopicPublic {
  id: string;
  slug: string;
  title: string;
  description: string | null;
}

export interface LeaderboardEntry {
  user_id: string;
  username: string;
  best_percentage: number;
  attempts_count: number;
}

export interface TopicLeaderboardResponse {
  topic: CanonicalTopicPublic;
  match_threshold: number;
  entries: LeaderboardEntry[];
}

export interface CanonicalTopicListResponse {
  topics: CanonicalTopicPublic[];
  match_threshold: number;
}

export interface RemapMyConceptsResponse {
  documents_processed: number;
  concepts_linked: number;
}

// ── Performance dashboard ───────────────────────────────────────────────────────

export interface PerformanceConceptScore {
  concept_id: string;
  concept_name: string;
  score: number;
  total: number;
  percentage: number;
}

export interface ActivityStats {
  courses_uploaded: number;
  courses_ready: number;
  flashcards_created: number;
  flashcards_read: number;
  summaries_generated: number;
  questions_generated: number;
  exams_created: number;
  exams_taken: number;
  avg_exam_score: number;
  best_exam_score: number;
}

export interface StudentPerformanceOverview {
  activity: ActivityStats;
  strengths: PerformanceConceptScore[];
  weaknesses: PerformanceConceptScore[];
  recommendations: string[];
  summary: string;
}

