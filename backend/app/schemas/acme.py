from datetime import datetime

from pydantic import BaseModel

from app.schemas.types import Name, Secret, Text


class AcmeApiKeyZoneCreate(BaseModel):
    name: Name
    key: Secret | None = None
    comment: Text | None = None


class AcmeApiKeyUpdate(BaseModel):
    name: Name | None = None
    comment: Text | None = None


class AcmeApiKeyOwnerUpdate(BaseModel):
    user_id: int


class AcmeApiKeyResponse(BaseModel):
    id: int
    name: str
    key_prefix: str
    zones: list[str]
    zone_name: str | None
    comment: str | None
    created_at: datetime
    last_used_at: datetime | None = None


class AcmeApiKeyCreated(AcmeApiKeyResponse):
    key: str


class AcmeApiKeyAdminResponse(AcmeApiKeyResponse):
    username: str | None = None
    user_id: int | None = None
