"""Schemas of the authentication API."""

from enum import StrEnum

from pydantic import BaseModel

from app.schemas.types import Password, Username


class LoginRequest(BaseModel):
    """Body of a local login."""

    username: Username
    password: Password


class Theme(StrEnum):
    """Interface theme of a user."""

    auto = "auto"
    light = "light"
    dark = "dark"


class ThemeUpdate(BaseModel):
    """Body of a theme change by the user."""

    theme: Theme


class UserResponse(BaseModel):
    """The current user."""

    id: int
    username: str
    email: str | None
    is_active: bool
    is_oidc: bool
    is_admin: bool
    is_account_admin: bool = False
    must_change_password: bool = False
    theme: Theme = Theme.auto


class OidcLoginResponse(BaseModel):
    """The URL of the identity provider to send the browser to."""

    authorization_url: str


class LogoutResponse(BaseModel):
    """The RP-initiated logout URL of the provider, if any."""

    # Set when the provider supports RP-initiated logout: the browser must be
    # sent there to terminate the SSO session as well.
    logout_url: str | None = None


class OidcConfig(BaseModel):
    """The public part of the OIDC settings, for the login page."""

    enabled: bool
    client_id: str | None = None
    local_login_disabled: bool = False


class ChangePasswordRequest(BaseModel):
    """Body of a password change by the user."""

    current_password: Password
    new_password: Password


class UpdateCheck(BaseModel):
    """The latest release of the application, when the check is enabled and succeeded."""

    enabled: bool
    latest_version: str | None = None
    url: str | None = None
