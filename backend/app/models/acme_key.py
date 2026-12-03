"""ACME API keys."""

from datetime import UTC, datetime

from sqlalchemy import Text
from sqlmodel import Field, SQLModel


class AcmeApiKey(SQLModel, table=True):
    """An ACME API key: allowed to change the TXT records of its zones. Stored hashed."""

    __tablename__ = "acmeapikey"  # pyright: ignore[reportAssignmentType]

    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(default=None, foreign_key="user.id", index=True)
    zone_name: str | None = Field(default=None, max_length=255)
    name: str = Field(max_length=100)
    key_prefix: str = Field(max_length=12)
    key_hash: str = Field(unique=True, index=True)
    zones: str = Field(default="[]", sa_type=Text)
    key_type: str = Field(default="acme", max_length=10)
    comment: str | None = Field(default=None, sa_type=Text)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    last_used_at: datetime | None = Field(default=None)
