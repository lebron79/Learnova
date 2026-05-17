import uuid
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, EmailStr, Field


STUDY_LEVELS = Literal[
    "High School",
    "Bachelor",
    "Master",
    "PhD",
    "Professional",
    "Self-learning",
]


# ── Request schemas ────────────────────────────────────────────────────────────

class UserRegister(BaseModel):
    email: EmailStr
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_-]+$")
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=255)
    age: int | None = Field(default=None, ge=5, le=120)
    specialite: str | None = Field(default=None, max_length=255)
    study_level: STUDY_LEVELS | None = None  # type: ignore[valid-type]
    avatar_url: str | None = Field(default=None, max_length=500)


# ── Response schemas ───────────────────────────────────────────────────────────

class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    username: str
    full_name: str | None
    age: int | None
    specialite: str | None
    study_level: str | None
    avatar_url: str | None
    is_active: bool
    is_verified: bool
    is_superuser: bool
    created_at: datetime

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    sub: str
    exp: int | None = None


class RefreshTokenRequest(BaseModel):
    refresh_token: str
