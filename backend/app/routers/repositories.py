from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_active_user
from app.database import get_db
from app.models.document import Document
from app.models.repository import Repository
from app.models.user import User
from app.schemas.repository import RepositoryCreate, RepositoryOut, RepositoryUpdate

router = APIRouter(prefix="/repositories", tags=["Repositories"])


@router.get("/", response_model=list[RepositoryOut], summary="List repositories for the current user")
async def list_repositories(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> list[RepositoryOut]:
    result = await db.execute(
        select(Repository)
        .where(Repository.user_id == current_user.id)
        .order_by(Repository.created_at.asc())
    )
    return [RepositoryOut.model_validate(repo) for repo in result.scalars().all()]


@router.post("/", response_model=RepositoryOut, status_code=status.HTTP_201_CREATED, summary="Create a repository")
async def create_repository(
    payload: RepositoryCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> RepositoryOut:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Repository name is required.")

    exists = await db.execute(
        select(Repository).where(Repository.user_id == current_user.id, Repository.name == name)
    )
    if exists.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A repository with this name already exists.")

    repo = Repository(user_id=current_user.id, name=name)
    db.add(repo)
    await db.commit()
    await db.refresh(repo)
    return RepositoryOut.model_validate(repo)


@router.patch("/{repository_id}", response_model=RepositoryOut, summary="Rename a repository")
async def update_repository(
    repository_id: uuid.UUID,
    payload: RepositoryUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> RepositoryOut:
    repo = (
        await db.execute(
            select(Repository).where(Repository.id == repository_id, Repository.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")

    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Repository name is required.")

    duplicate = await db.execute(
        select(Repository).where(
            Repository.user_id == current_user.id,
            Repository.name == name,
            Repository.id != repository_id,
        )
    )
    if duplicate.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A repository with this name already exists.")

    repo.name = name
    await db.commit()
    await db.refresh(repo)
    return RepositoryOut.model_validate(repo)


@router.delete(
    "/{repository_id}",
    status_code=status.HTTP_200_OK,
    response_class=Response,
    summary="Delete a repository",
)
async def delete_repository(
    repository_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> None:
    repo = (
        await db.execute(
            select(Repository).where(Repository.id == repository_id, Repository.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")

    docs = (
        await db.execute(select(Document).where(Document.repository_id == repository_id))
    ).scalars().all()
    for doc in docs:
        doc.repository_id = None

    await db.delete(repo)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
