from __future__ import annotations

import uuid

from pydantic import BaseModel, Field


class CanonicalTopicPublic(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    description: str | None = None

    model_config = {"from_attributes": True}


class LeaderboardEntry(BaseModel):
    user_id: uuid.UUID
    username: str
    best_percentage: float
    attempts_count: int = Field(ge=0)


class TopicLeaderboardResponse(BaseModel):
    topic: CanonicalTopicPublic
    match_threshold: float
    entries: list[LeaderboardEntry]


class CanonicalTopicListResponse(BaseModel):
    topics: list[CanonicalTopicPublic]
    match_threshold: float


class RemapMyConceptsResponse(BaseModel):
    documents_processed: int
    concepts_linked: int
