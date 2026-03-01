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

export interface QuestionListResponse {
  document_id: string;
  total: number;
  questions: QuestionOut[];
}

// ── Exam Engine (Phase 7) ─────────────────────────────────────────────────────

export type ExamStatus = "draft" | "ready";
export type AttemptStatus = "in_progress" | "submitted" | "graded";
export type GradingMethod = "exact_match" | "embedding" | "llm_judge";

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
  document_id: string;
  title: string;
  description?: string;
  total_questions?: number;
  time_limit_minutes?: number | null;
  easy_fraction?: number;
  medium_fraction?: number;
  hard_fraction?: number;
  concept_ids?: string[];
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
