"""Cross-student leaderboards by canonical topic (embedding-matched concepts)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.deps import get_current_active_user
from app.database import get_db
from app.models.user import User
from app.schemas.leaderboard import (
    CanonicalTopicListResponse,
    RemapMyConceptsResponse,
    TopicLeaderboardResponse,
)
from app.services.leaderboard_service import (
    leaderboard_for_topic_svc,
    list_canonical_topics_svc,
    remap_my_concepts_svc,
)

router = APIRouter(prefix="/leaderboards", tags=["Leaderboards"])


@router.get("/topics", response_model=CanonicalTopicListResponse)
async def list_canonical_topics(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> CanonicalTopicListResponse:
    _ = current_user
    return await list_canonical_topics_svc(db, settings)


@router.get("/topics/{slug}", response_model=TopicLeaderboardResponse)
async def leaderboard_for_topic(
    slug: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> TopicLeaderboardResponse:
    _ = current_user
    return await leaderboard_for_topic_svc(db, settings, slug)


@router.post("/remap-my-concepts", response_model=RemapMyConceptsResponse)
async def remap_my_concepts(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> RemapMyConceptsResponse:
    """Re-run canonical matching for all of your documents (e.g. after upgrade)."""
    return await remap_my_concepts_svc(db, settings, current_user)
