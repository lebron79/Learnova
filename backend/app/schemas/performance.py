from __future__ import annotations

from pydantic import BaseModel, Field


class PerformanceConceptScore(BaseModel):
    concept_id: str
    concept_name: str
    score: float
    total: int
    percentage: float


class ActivityStats(BaseModel):
    courses_uploaded: int = 0
    courses_ready: int = 0
    flashcards_created: int = 0
    flashcards_read: int = 0
    summaries_generated: int = 0
    questions_generated: int = 0
    exams_created: int = 0
    exams_taken: int = 0
    avg_exam_score: float = 0.0
    best_exam_score: float = 0.0


class StudentPerformanceOverview(BaseModel):
    activity: ActivityStats
    strengths: list[PerformanceConceptScore] = Field(default_factory=list)
    weaknesses: list[PerformanceConceptScore] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    summary: str


class FlashcardReadIn(BaseModel):
    flashcard_ids: list[str] = Field(default_factory=list)


class FlashcardReadOut(BaseModel):
    tracked: int
    total_unique_read: int
