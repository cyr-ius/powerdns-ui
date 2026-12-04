"""Schemas of the personal access tokens."""

from datetime import datetime
from enum import IntEnum

from pydantic import BaseModel

from app.schemas.types import Name, Secret, Text


class TokenDurationDays(IntEnum):
    """Durations offered when creating a token (days). Absent => unlimited."""

    SEVEN = 7
    THIRTY = 30
    NINETY = 90
    ONE_EIGHTY = 180
    THREE_SIXTY_FIVE = 365


class TokenCreate(BaseModel):
    """Body of a token creation; an empty token is generated."""

    name: Name
    token: Secret | None = None
    comment: Text | None = None
    duration_days: TokenDurationDays | None = None


class TokenUpdate(BaseModel):
    """Body of a token update."""

    comment: Text | None = None


class TokenResponse(BaseModel):
    """A token, without its secret."""

    id: int
    name: str
    token_prefix: str
    comment: str | None
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None = None
    is_expired: bool


class TokenCreated(TokenResponse):
    """A token just created: the only response that carries its secret."""

    token: str


class TokenAdminResponse(TokenResponse):
    """A token with its owner, for the administration."""

    username: str | None = None
    user_id: int | None = None
