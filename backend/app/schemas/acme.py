"""Schemas of the ACME API keys (DNS-01 challenges)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.types import Name, Text


class AcmeApiKeyZoneCreate(BaseModel):
    """Body of the creation of an ACME key for a zone: the key is always generated.

    An unknown field (such as a key of the caller's own) is refused, rather than
    silently ignored: a chosen key may be weak or already used by someone else.
    """

    model_config = ConfigDict(extra="forbid")

    name: Name
    comment: Text | None = None


class AcmeApiKeyUpdate(BaseModel):
    """Body of an ACME key update."""

    name: Name | None = None
    comment: Text | None = None


class AcmeApiKeyOwnerUpdate(BaseModel):
    """Body of the transfer of an ACME key to another user."""

    user_id: int


class AcmeApiKeyResponse(BaseModel):
    """An ACME key, without its secret."""

    id: int
    name: str
    key_prefix: str
    zones: list[str]
    zone_name: str | None
    comment: str | None
    created_at: datetime
    last_used_at: datetime | None = None


class AcmeApiKeyCreated(AcmeApiKeyResponse):
    """An ACME key just created: the only response that carries its secret."""

    key: str


class AcmeApiKeyAdminResponse(AcmeApiKeyResponse):
    """An ACME key with its owner, for the administration."""

    username: str | None = None
    user_id: int | None = None
