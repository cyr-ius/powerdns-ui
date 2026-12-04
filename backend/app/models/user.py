"""Users."""

from datetime import UTC, datetime

from sqlalchemy import Index
from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    """A user, local or provisioned by OIDC."""

    __table_args__ = (Index("ix_user_oidc_identity", "oidc_issuer", "oidc_subject", unique=True),)

    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(unique=True, index=True, max_length=50)
    email: str | None = Field(default=None)
    hashed_password: str | None = Field(default=None)
    is_active: bool = Field(default=True)
    is_oidc: bool = Field(default=False)
    is_admin: bool = Field(default=False)
    # Bumped on logout, password change or deactivation: every session JWT
    # carries the version it was issued with, so older ones stop being accepted.
    token_version: int = Field(default=0)
    # Set for the initial admin and by the CLI password reset: the API refuses
    # everything but the password change until the user picks their own.
    must_change_password: bool = Field(default=False)
    # Interface theme chosen by the user: auto, light or dark.
    theme: str = Field(default="auto", max_length=10)
    # Stable OIDC identity (issuer, subject); preferred_username can change.
    oidc_issuer: str | None = Field(default=None, max_length=255)
    oidc_subject: str | None = Field(default=None, max_length=255)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
