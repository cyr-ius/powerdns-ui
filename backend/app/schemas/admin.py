"""Schemas of the administration API: users, accounts, OIDC, record types."""

from pydantic import BaseModel, Field, field_validator

from app.models.account import ZoneRole
from app.schemas.types import (
    MAX_LIST,
    MAX_SMALL_LIST,
    Email,
    Name,
    Password,
    RecordTypeName,
    Secret,
    Text,
    Url,
    Username,
)


class AdminUserResponse(BaseModel):
    """A user as listed in the administration."""

    id: int
    username: str
    email: str | None
    is_active: bool
    is_oidc: bool
    is_admin: bool
    accounts: list[str]
    account_roles: dict[str, str] = {}


class UserBasicResponse(BaseModel):
    """The id and name of a user, for pickers."""

    id: int
    username: str


class ZoneMemberResponse(BaseModel):
    """A member of the account of a zone, with their role."""

    user_id: int
    username: str
    email: str | None
    role: str


class ZoneMemberAdd(BaseModel):
    """Body of the addition of a member to the account of a zone."""

    user_id: int
    role: ZoneRole


class ZoneMemberUpdate(BaseModel):
    """Body of the change of the role of a member."""

    role: ZoneRole


class UserCreateRequest(BaseModel):
    """Body of the creation of a local user."""

    username: Username
    password: Password
    email: Email | None = None
    is_admin: bool = False


class UserUpdateRequest(BaseModel):
    """Body of a user update; absent fields are left unchanged."""

    email: Email | None = None
    is_admin: bool | None = None
    is_active: bool | None = None


class ResetPasswordRequest(BaseModel):
    """Body of a password reset by an administrator."""

    new_password: Password


class AccountResponse(BaseModel):
    """An account with its number of members."""

    id: int
    name: str
    description: str | None
    user_count: int


class AccountCreate(BaseModel):
    """Body of an account creation."""

    name: Name
    description: Text | None = None


class AccountUpdate(BaseModel):
    """Body of an account update; absent fields are left unchanged."""

    name: Name | None = None
    description: Text | None = None


class UserAccountAssign(BaseModel):
    """Body of the replacement of the members of an account."""

    user_ids: list[int] = Field(max_length=MAX_LIST)


class OidcSettingsResponse(BaseModel):
    """The OIDC connector settings, without the client secret."""

    enabled: bool
    client_id: str
    # Write-only: always empty in a response, client_secret_set tells if one is stored.
    client_secret: str = ""
    client_secret_set: bool = False
    discovery_url: str
    redirect_uri: str
    scopes: str
    local_login_disabled: bool = False
    post_logout_redirect_uri: str = ""
    # Fields pinned by environment variables: read-only in the settings screen.
    env_locked: list[str] = []


class OidcSettingsUpdate(BaseModel):
    """Body of the OIDC connector settings; an empty secret keeps the stored one."""

    enabled: bool
    client_id: Text = ""
    client_secret: Secret = ""
    discovery_url: Url = ""
    redirect_uri: Url = ""
    scopes: Text = "openid email profile"
    local_login_disabled: bool = False
    post_logout_redirect_uri: Url = ""


# ── Record Types ──────────────────────────────────────────────────────────────


class RecordTypeResponse(BaseModel):
    """A record type of the catalogue."""

    id: int
    name: str
    enabled: bool
    applicable_to: str


class RecordTypeCreate(BaseModel):
    """Body of the addition of a record type to the catalogue."""

    name: RecordTypeName
    enabled: bool = True
    applicable_to: str = "both"

    @field_validator("applicable_to")
    @classmethod
    def validate_applicable_to(cls, v: str) -> str:
        """Accept only direct, reverse or both."""
        if v not in ("direct", "reverse", "both"):
            raise ValueError("applicable_to must be 'direct', 'reverse', or 'both'")
        return v


class RecordTypeUpdate(BaseModel):
    """Body of a record type update; absent fields are left unchanged."""

    enabled: bool | None = None
    applicable_to: str | None = None

    @field_validator("applicable_to")
    @classmethod
    def validate_applicable_to(cls, v: str | None) -> str | None:
        """Accept only direct, reverse or both, when given."""
        if v is not None and v not in ("direct", "reverse", "both"):
            raise ValueError("applicable_to must be 'direct', 'reverse', or 'both'")
        return v


# ── Zone Record Types ─────────────────────────────────────────────────────────


class ZoneRecordTypesResponse(BaseModel):
    """The record types allowed on a zone, and whether the zone has its own list."""

    types: list[str]
    is_custom: bool


class ZoneRecordTypesUpdate(BaseModel):
    """Body of the list of a zone; an empty list falls back to the catalogue."""

    types: list[RecordTypeName] = Field(max_length=MAX_SMALL_LIST)
