"""Personal access tokens."""

from datetime import UTC, datetime

from sqlalchemy import Text
from sqlmodel import Field, SQLModel


class PersonalAccessToken(SQLModel, table=True):
    """A personal access token of a user. Stored hashed."""

    __tablename__ = "personalaccesstoken"  # pyright: ignore[reportAssignmentType]

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    name: str = Field(max_length=100)
    token_prefix: str = Field(max_length=12)
    token_hash: str = Field(unique=True, index=True)
    comment: str | None = Field(default=None, sa_type=Text)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime | None = Field(default=None)
    last_used_at: datetime | None = Field(default=None)
