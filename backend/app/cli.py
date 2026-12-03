"""Administration command line.

Run it from the ``backend`` directory, or in the container::

    python -m app.cli reset-password [USERNAME]

The command prints the generated password on the standard output, never in the
logs, and the user must change it at their next login.
"""

import argparse
import asyncio
import secrets
import string
import sys
from collections.abc import Sequence

from app.config import settings
from app.database import async_session, engine, init_db
from app.dependencies import password_meets_policy
from app.services import admin_service, auth_service
from app.services.audit_service import AuditLogger

EXIT_OK = 0
EXIT_ERROR = 1

_PASSWORD_ALPHABET = string.ascii_letters + string.digits + "!#$%&*+-=?@^_"
_PASSWORD_LENGTH = 20


def generate_password() -> str:
    """Return a random password that follows the password policy."""
    while True:
        password = "".join(secrets.choice(_PASSWORD_ALPHABET) for _ in range(_PASSWORD_LENGTH))
        if password_meets_policy(password):
            return password


async def reset_password(username: str) -> str:
    """Give ``username`` a generated password to change at the next login; return it.

    The initial admin account is created when it does not exist yet. Raises
    ``LookupError`` for an unknown user and ``ValueError`` for an OIDC user.
    """
    await init_db()
    async with async_session() as db:
        user = await auth_service.get_user_by_username(db, username)
        if user is None:
            if username != settings.admin_username:
                raise LookupError(f"Unknown user: {username}")
            user = await auth_service.create_user(db, username=username, is_admin=True)
        if user.is_oidc:
            raise ValueError(f"{username} is an SSO account: it has no local password")
        password = generate_password()
        await admin_service.reset_password(db, user, password, must_change=True)
        await AuditLogger(db, "cli").success("reset_password", "user", username)
    return password


async def _run_reset_password(username: str) -> str:
    """Reset the password, then release the database connections."""
    try:
        return await reset_password(username)
    finally:
        await engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return its exit code."""
    parser = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    reset = commands.add_parser(
        "reset-password",
        help="generate a new password for a local user, to change at the next login",
    )
    reset.add_argument(
        "username",
        nargs="?",
        default=settings.admin_username,
        help="the user (default: ADMIN_USERNAME, created if missing)",
    )
    args = parser.parse_args(argv)

    try:
        password = asyncio.run(_run_reset_password(args.username))
    except (LookupError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print(f"New password of {args.username}: {password}")
    print("It must be changed at the next login.")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
