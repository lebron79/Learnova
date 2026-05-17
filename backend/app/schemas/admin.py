from __future__ import annotations

import uuid
from datetime import datetime, date

from pydantic import BaseModel, Field


class FlashcardReviewUpsertIn(BaseModel):
    points_awarded: int = Field(ge=0)
    max_points: int = Field(default=5, ge=1, le=100)
    is_correct: bool
    feedback: str | None = Field(default=None, max_length=2000)


class AutoFlashcardReviewIn(BaseModel):
    max_points: int = Field(default=5, ge=1, le=100)


class AutoReviewDocumentIn(BaseModel):
    max_points: int = Field(default=5, ge=1, le=100)
    only_pending: bool = Field(default=True)


class AutoReviewDocumentResponse(BaseModel):
    document_id: uuid.UUID
    total_flashcards: int
    processed: int
    skipped: int
    failed: int


class AdminFlashcardReviewItem(BaseModel):
    review_id: uuid.UUID | None
    flashcard_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    concept_id: uuid.UUID | None
    difficulty: str
    front: str
    back: str
    points_awarded: int | None
    max_points: int | None
    is_correct: bool | None
    feedback: str | None
    reviewed_at: datetime | None


class AdminFlashcardReviewListResponse(BaseModel):
    total: int
    items: list[AdminFlashcardReviewItem]


class DifficultyMetric(BaseModel):
    difficulty: str
    reviewed_count: int
    correct_count: int
    accuracy: float
    avg_points: float


class DocumentMetric(BaseModel):
    document_id: uuid.UUID
    document_name: str
    reviewed_count: int
    correct_count: int
    accuracy: float
    avg_points: float


class DailyMetric(BaseModel):
    day: date
    reviewed_count: int
    correct_count: int
    accuracy: float
    avg_points: float


class AdminFlashcardMetricsResponse(BaseModel):
    total_flashcards: int
    reviewed_flashcards: int
    pending_flashcards: int
    total_reviews: int
    correct_reviews: int
    accuracy: float
    avg_points: float
    avg_points_percent: float
    difficulty_breakdown: list[DifficultyMetric]
    document_breakdown: list[DocumentMetric]
    daily_breakdown: list[DailyMetric]


# ── Exam question bank (grading QA) ───────────────────────────────────────────


class AdminQuestionItem(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    concept_id: uuid.UUID | None
    stem: str
    question_type: str
    options: dict[str, str] | None
    answer: str
    explanation: str
    difficulty: str
    citations: list[str]
    grading_aliases: list[str]
    grading_verified: bool
    created_at: datetime


class AdminQuestionListResponse(BaseModel):
    total: int
    items: list[AdminQuestionItem]


class AdminQuestionUpdate(BaseModel):
    grading_aliases: list[str] = Field(default_factory=list)
    grading_verified: bool = False


class QuestionGradingPreviewIn(BaseModel):
    sample_student_answer: str = Field(default="", max_length=8000)


class SimilarityDetailRow(BaseModel):
    role: str
    reference_excerpt: str
    cosine_similarity: float
    cross_encoder_similarity: float | None = None


class GradingModelConfigOut(BaseModel):
    model_version: str
    borderline_low: float
    full_credit: float
    cross_encoder_enabled: bool
    cross_encoder_weight: float
    embedding_model: str
    reranker_model: str
    updated_at: str | None = None


class GradingModelConfigUpdate(BaseModel):
    borderline_low: float | None = Field(default=None, ge=0.0, le=1.0)
    full_credit: float | None = Field(default=None, ge=0.0, le=1.0)
    cross_encoder_enabled: bool | None = None
    cross_encoder_weight: float | None = Field(default=None, ge=0.0, le=1.0)


class QuestionGradingPreviewOut(BaseModel):
    sample_student_answer: str
    best_cosine_similarity: float
    best_combined_similarity: float | None = None
    best_cross_encoder_similarity: float | None = None
    grading_model_version: str | None = None
    points_if_graded_now: float
    thresholds: dict[str, float]
    per_reference: list[SimilarityDetailRow]
    notes: list[str]


# ── Admin monitoring (users + LLM usage) ──────────────────────────────────────


class DailyTokenMetric(BaseModel):
    day: date
    calls: int
    total_tokens: int


class MonitoringOverviewResponse(BaseModel):
    total_users: int
    active_users: int
    total_llm_calls: int
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    tokens_last_30_days: int
    calls_last_30_days: int
    by_operation: dict[str, int]
    daily_tokens: list[DailyTokenMetric]


class AdminUserUsageRow(BaseModel):
    user_id: uuid.UUID
    email: str
    username: str
    is_active: bool
    created_at: datetime
    llm_calls_total: int
    llm_tokens_total: int


class AdminUserUsageListResponse(BaseModel):
    total_users: int
    offset: int
    limit: int
    items: list[AdminUserUsageRow]


# ── Figure extraction diagnostics ─────────────────────────────────────────────


class FigureExtractionOverview(BaseModel):
    total_documents: int
    documents_ready: int
    documents_processing: int
    documents_error: int
    documents_ready_zero_figures: int
    total_figures: int
    total_figure_chunks: int
    figures_with_ocr: int
    figures_without_ocr: int
    figures_missing_image_path: int
    figures_file_missing_on_disk: int


class AdminDocumentFigureRow(BaseModel):
    document_id: uuid.UUID
    original_filename: str
    owner_email: str
    status: str
    page_count: int
    figure_count: int
    figure_chunk_count: int
    figures_with_ocr: int
    figures_without_ocr: int
    figures_missing_image_path: int
    figures_file_missing_on_disk: int
    health: str
    diagnostic_hint: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class FigurePipelineStatus(BaseModel):
    ocr_engine: str
    ocr_ready: bool
    paddleocr_installed: bool
    pytesseract_installed: bool
    tesseract_binary: bool | None = None
    surya_importable: bool
    surya_layout_enabled: bool = False
    bitmap_fallback: bool = True
    notes: list[str] = Field(default_factory=list)


class FigureExtractionDiagnosticsResponse(BaseModel):
    pipeline: FigurePipelineStatus
    overview: FigureExtractionOverview
    documents: list[AdminDocumentFigureRow]
