from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.llm_usage import LlmUsageLog


@dataclass(frozen=True)
class LLMAuditContext:
    """Passed into study generation so each LLM call can record usage."""

    db: AsyncSession
    user_id: uuid.UUID
    document_id: uuid.UUID | None = None


async def persist_llm_usage(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    document_id: uuid.UUID | None,
    operation: str,
    provider: str,
    model: str | None,
    prompt_tokens: int | None,
    completion_tokens: int | None,
    total_tokens: int | None = None,
) -> None:
    tot = total_tokens
    if tot is None and prompt_tokens is not None and completion_tokens is not None:
        tot = prompt_tokens + completion_tokens
    db.add(
        LlmUsageLog(
            user_id=user_id,
            document_id=document_id,
            operation=operation[:64],
            provider=provider[:32],
            model=(model or "")[:128] or None,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=tot,
        )
    )
    await db.flush()
