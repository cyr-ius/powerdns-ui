"""Administration: users, accounts, members and the OIDC connector settings."""

import asyncio
from typing import Any

import httpx
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import env_overrides
from app.exceptions import ConflictError, SecretRequiredError
from app.models.account import Account, UserAccount, ZoneRole
from app.models.acme_key import AcmeApiKey
from app.models.oidc_settings import OidcSettings
from app.models.token import PersonalAccessToken
from app.models.user import User
from app.services.auth_service import hash_password, revoke_sessions
from app.services.pdns_service import pdns_api_error, pdns_request
from app.services.token_service import delete_user_tokens

# ── Users ─────────────────────────────────────────────────────────────────────


async def list_users(db: AsyncSession) -> list[dict[str, Any]]:
    """Return every user with their accounts and their role in each."""
    result = await db.exec(select(User))
    users = result.all()
    output = []
    for user in users:
        accounts = await get_user_account_names(db, user.id)  # type: ignore[arg-type]
        account_roles = await get_user_account_roles(db, user.id)  # type: ignore[arg-type]
        output.append({**user.model_dump(), "accounts": accounts, "account_roles": account_roles})
    return output


async def count_active_admins(db: AsyncSession) -> int:
    """Return the number of active super admins: a disabled one cannot sign in."""
    result = await db.exec(
        select(User).where(User.is_admin == True, User.is_active == True)  # noqa: E712
    )
    return len(result.all())


async def count_active_oidc_admins(db: AsyncSession) -> int:
    """Count admins able to sign in through OIDC (active, admin, OIDC-provisioned).

    These are the only admins who can still authenticate once local login is
    disabled, so this count guards against locking everyone out.
    """
    result = await db.exec(
        select(User).where(
            User.is_admin == True,  # noqa: E712
            User.is_active == True,  # noqa: E712
            User.is_oidc == True,  # noqa: E712
        )
    )
    return len(result.all())


async def _oidc_only(db: AsyncSession) -> bool:
    """Tell whether local login is disabled, leaving OIDC as the only way in."""
    cfg = await get_oidc_settings(db)
    return bool(cfg and cfg.enabled and cfg.local_login_disabled)


async def check_user_change(
    db: AsyncSession, user: User, *, demoting: bool, deactivating: bool
) -> None:
    """Refuse to demote or deactivate the last admin able to sign in.

    Raises ConflictError for the last super admin, and for the last OIDC admin
    while local login is disabled (the only admins who can still sign in then).
    """
    if not (demoting or deactivating):
        return
    if user.is_admin and user.is_active and await count_active_admins(db) <= 1:
        action = "demote" if demoting else "deactivate"
        raise ConflictError(f"Cannot {action} the last super admin")
    if (
        user.is_oidc
        and user.is_admin
        and user.is_active
        and await _oidc_only(db)
        and await count_active_oidc_admins(db) <= 1
    ):
        action = "demote" if demoting else "deactivate"
        raise ConflictError(f"Cannot {action} the last OIDC admin while local login is disabled")


async def check_user_deletion(db: AsyncSession, user: User) -> None:
    """Refuse to delete the last OIDC admin while local login is disabled."""
    if (
        user.is_oidc
        and user.is_admin
        and user.is_active
        and await _oidc_only(db)
        and await count_active_oidc_admins(db) <= 1
    ):
        raise ConflictError("Cannot delete the last OIDC admin while local login is disabled")


async def check_oidc_settings_change(
    db: AsyncSession, *, enabled: bool, local_login_disabled: bool
) -> None:
    """Refuse to disable local login when no active OIDC admin could sign in."""
    if enabled and local_login_disabled and await count_active_oidc_admins(db) < 1:
        raise ConflictError("Cannot disable local login without an active OIDC admin")


async def list_users_basic(db: AsyncSession) -> list[dict[str, Any]]:
    """Return the id and name of every active user."""
    result = await db.exec(select(User).where(User.is_active == True))  # noqa: E712
    return [{"id": u.id, "username": u.username} for u in result.all()]


async def get_user_by_id(db: AsyncSession, user_id: int) -> User | None:
    """Return the user with this id, if any."""
    result = await db.exec(select(User).where(User.id == user_id))
    return result.first()


async def create_local_user(
    db: AsyncSession,
    username: str,
    password: str,
    email: str | None = None,
    is_admin: bool = False,
) -> User:
    """Create a local user with a hashed password."""
    user = User(
        username=username,
        email=email,
        hashed_password=await asyncio.to_thread(hash_password, password),
        is_oidc=False,
        is_admin=is_admin,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def update_user(db: AsyncSession, user: User, data: dict[str, Any]) -> User:
    """Apply the given fields to a user; deactivating them ends their sessions."""
    if data.get("is_active") is False and user.is_active:
        revoke_sessions(user)
    for key, value in data.items():
        if value is not None:
            setattr(user, key, value)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def reset_password(
    db: AsyncSession,
    user: User,
    new_password: str,
    must_change: bool = False,
    keep_tokens: bool = False,
) -> None:
    """Set a new password, end every session of the user and revoke their access tokens.

    ``must_change`` makes the user pick their own password at the next login.
    ``keep_tokens`` leaves their personal access tokens valid.
    """
    if not keep_tokens:
        await delete_user_tokens(db, user.id)  # type: ignore[arg-type]
    user.hashed_password = await asyncio.to_thread(hash_password, new_password)
    user.must_change_password = must_change
    revoke_sessions(user)
    db.add(user)
    await db.commit()


async def delete_user(db: AsyncSession, user: User) -> None:
    """Delete a user, their memberships and tokens; their ACME keys lose their owner."""
    # Remove account memberships first
    assoc = await db.exec(select(UserAccount).where(UserAccount.user_id == user.id))
    for row in assoc.all():
        await db.delete(row)
    # Revoke the personal access tokens: an orphan token would authenticate as
    # the next user given the same id (SQLite reuses the last one).
    tokens = await db.exec(
        select(PersonalAccessToken).where(PersonalAccessToken.user_id == user.id)
    )
    for token in tokens.all():
        await db.delete(token)
    # Detach ACME keys from their creator: they stay valid (authorization is
    # carried by the zone) but no longer point to a deleted user.
    keys = await db.exec(select(AcmeApiKey).where(AcmeApiKey.user_id == user.id))
    for key in keys.all():
        key.user_id = None
        db.add(key)
    await db.delete(user)
    await db.commit()


# ── Accounts ──────────────────────────────────────────────────────────────────


async def list_accounts(db: AsyncSession) -> list[dict[str, Any]]:
    """Return every account with its number of members."""
    result = await db.exec(select(Account))
    accounts = result.all()
    output = []
    for acc in accounts:
        output.append({**acc.model_dump(), "user_count": await count_account_users(db, acc)})
    return output


async def count_account_users(db: AsyncSession, account: Account) -> int:
    """Return the number of users who belong to an account."""
    result = await db.exec(select(UserAccount).where(UserAccount.account_id == account.id))
    return len(result.all())


async def get_account_by_id(db: AsyncSession, account_id: int) -> Account | None:
    """Return the account with this id, if any."""
    result = await db.exec(select(Account).where(Account.id == account_id))
    return result.first()


async def get_account_by_name(db: AsyncSession, name: str) -> Account | None:
    """Return the account with this name, if any."""
    result = await db.exec(select(Account).where(Account.name == name))
    return result.first()


async def create_account(db: AsyncSession, name: str, description: str | None = None) -> Account:
    """Create an account."""
    account = Account(name=name, description=description)
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return account


async def update_account(db: AsyncSession, account: Account, data: dict[str, Any]) -> Account:
    """Apply the given fields to an account; its zones follow a new name.

    The zones go first: if PowerDNS fails halfway, the account keeps its former
    name and renaming it again moves the zones left.
    """
    name = data.get("name")
    if name is not None and name != account.name:
        other = await get_account_by_name(db, name)
        if other is not None and other.id != account.id:
            raise ConflictError("An account with this name already exists")
        await _set_account_on_zones(account.name, name)
    for key, value in data.items():
        if value is not None:
            setattr(account, key, value)
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return account


async def delete_account(db: AsyncSession, account: Account) -> None:
    """Delete an account and its memberships, and detach its zones in PowerDNS."""
    # Detach PowerDNS zones still referencing this account by name, otherwise
    # they would keep pointing to an account that no longer exists.
    await _set_account_on_zones(account.name, "")
    assoc = await db.exec(select(UserAccount).where(UserAccount.account_id == account.id))
    for row in assoc.all():
        await db.delete(row)
    await db.delete(account)
    await db.commit()


async def _set_account_on_zones(account_name: str, new_name: str) -> None:
    """Give every PowerDNS zone of an account another one; an empty name detaches them."""
    try:
        zones = await pdns_request("GET", "/servers/localhost/zones")
        for zone in zones:
            if (zone.get("account") or "") == account_name:
                await pdns_request(
                    "PUT",
                    f"/servers/localhost/zones/{zone['id']}",
                    json={"account": new_name},
                )
    except httpx.HTTPStatusError as exc:
        raise pdns_api_error(exc) from exc


async def set_account_users(
    db: AsyncSession,
    account_id: int,
    user_ids: list[int],
    role: ZoneRole = ZoneRole.admin,
) -> None:
    """Replace the members of an account, all with the same role."""
    existing = await db.exec(select(UserAccount).where(UserAccount.account_id == account_id))
    for row in existing.all():
        await db.delete(row)
    for uid in user_ids:
        db.add(UserAccount(user_id=uid, account_id=account_id, role=role))
    await db.commit()


async def get_user_account_names(db: AsyncSession, user_id: int) -> list[str]:
    """Return the names of the accounts of a user."""
    result = await db.exec(
        select(Account.name)
        .join(UserAccount, UserAccount.account_id == Account.id)  # type: ignore[arg-type]
        .where(UserAccount.user_id == user_id)
    )
    return list(result.all())


async def get_user_account_roles(db: AsyncSession, user_id: int) -> dict[str, str]:
    """Return the role of a user in each of their accounts, by account name."""
    uas_result = await db.exec(select(UserAccount).where(UserAccount.user_id == user_id))
    uas = uas_result.all()
    output: dict[str, str] = {}
    for ua in uas:
        acc_result = await db.exec(select(Account).where(Account.id == ua.account_id))
        acc = acc_result.first()
        if acc:
            output[acc.name] = str(ua.role)
    return output


async def user_is_account_admin(db: AsyncSession, user_id: int) -> bool:
    """Tell whether the user is admin of at least one account."""
    result = await db.exec(
        select(UserAccount).where(
            UserAccount.user_id == user_id,
            UserAccount.role == ZoneRole.admin,
        )
    )
    return result.first() is not None


async def get_user_role_for_account(
    db: AsyncSession, user_id: int, account_name: str
) -> UserAccount | None:
    """Return the membership of a user in an account, if any."""
    account = await get_account_by_name(db, account_name)
    if account is None:
        return None
    result = await db.exec(
        select(UserAccount).where(
            UserAccount.user_id == user_id,
            UserAccount.account_id == account.id,
        )
    )
    return result.first()


async def list_account_members(db: AsyncSession, account_name: str) -> list[dict[str, Any]]:
    """Return the members of an account with their role."""
    account = await get_account_by_name(db, account_name)
    if account is None:
        return []
    uas_result = await db.exec(select(UserAccount).where(UserAccount.account_id == account.id))
    uas = uas_result.all()
    output = []
    for ua in uas:
        user_result = await db.exec(select(User).where(User.id == ua.user_id))
        user = user_result.first()
        if user:
            output.append(
                {
                    "user_id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "role": str(ua.role),
                }
            )
    return output


async def upsert_account_member(
    db: AsyncSession, account_name: str, user_id: int, role: ZoneRole
) -> None:
    """Add a user to an account, or change their role there."""
    account = await get_account_by_name(db, account_name)
    if account is None or account.id is None:
        return
    result = await db.exec(
        select(UserAccount).where(
            UserAccount.user_id == user_id, UserAccount.account_id == account.id
        )
    )
    ua = result.first()
    if ua:
        ua.role = role
        db.add(ua)
    else:
        db.add(UserAccount(user_id=user_id, account_id=account.id, role=role))
    await db.commit()


async def remove_account_member(db: AsyncSession, account_name: str, user_id: int) -> bool:
    """Remove a user from an account; return whether they were a member."""
    account = await get_account_by_name(db, account_name)
    if account is None or account.id is None:
        return False
    result = await db.exec(
        select(UserAccount).where(
            UserAccount.user_id == user_id, UserAccount.account_id == account.id
        )
    )
    ua = result.first()
    if not ua:
        return False
    await db.delete(ua)
    await db.commit()
    return True


# ── OIDC Settings ─────────────────────────────────────────────────────────────


# Where the client secret goes: changing one of them requires the secret again.
_OIDC_SECRET_SCOPE = ("client_id", "discovery_url")


def oidc_env_locked_fields() -> list[str]:
    """OIDC fields pinned by the environment: the UI renders them read-only."""
    return sorted(env_overrides("oidc_"))


async def _load_oidc_row(db: AsyncSession) -> OidcSettings | None:
    """Return the stored OIDC settings row, without the environment."""
    result = await db.exec(select(OidcSettings).where(OidcSettings.id == 1))
    return result.first()


async def get_oidc_settings(db: AsyncSession) -> OidcSettings | None:
    """Stored OIDC configuration with the environment applied on top.

    The merge happens on a detached copy so that environment-provided values are
    never written back to the database: unsetting the variable must restore the
    stored configuration.
    """
    row = await _load_oidc_row(db)
    overrides = env_overrides("oidc_")
    if row is None and not overrides:
        return None
    merged = OidcSettings(**row.model_dump()) if row else OidcSettings(id=1)
    for key, value in overrides.items():
        setattr(merged, key, value)
    return merged


async def upsert_oidc_settings(db: AsyncSession, data: dict[str, Any]) -> OidcSettings:
    """Store the OIDC settings; an empty client secret keeps the stored one.

    The stored secret is kept only for the same provider and client: otherwise
    it would be sent to whatever token endpoint the new settings point to.
    """
    # The secret is never sent to the browser, so the form sends it back empty.
    if not data.get("client_secret"):
        data = {k: v for k, v in data.items() if k != "client_secret"}
        stored = await get_oidc_settings(db)
        if stored is not None and stored.client_secret:
            effective = {**data, **env_overrides("oidc_")}
            if any(
                effective.get(field, getattr(stored, field)) != getattr(stored, field)
                for field in _OIDC_SECRET_SCOPE
            ):
                raise SecretRequiredError(
                    "Type the client secret again: the provider or the client changed"
                )
    # Environment-pinned fields are authoritative; ignore whatever the client
    # submitted for them rather than persisting a value that would be shadowed.
    locked = env_overrides("oidc_")
    existing = await _load_oidc_row(db)
    if existing:
        for key, value in data.items():
            if key not in locked:
                setattr(existing, key, value)
        db.add(existing)
    else:
        existing = OidcSettings(id=1, **{k: v for k, v in data.items() if k not in locked})
        db.add(existing)
    await db.commit()
    await db.refresh(existing)
    return await get_oidc_settings(db)  # type: ignore[return-value]
