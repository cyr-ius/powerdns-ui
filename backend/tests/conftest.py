"""Test settings: an isolated data directory, without the developer's .env."""

import os
import secrets
import tempfile

# Set before the app is imported: the settings and the database engine are
# built at import time.
_DATA_DIR = tempfile.mkdtemp(prefix="powerdns-ui-tests-")
os.environ["DATA_DIR"] = _DATA_DIR
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_DATA_DIR}/database.db"
os.environ["PDNS_AUTH_API_URL"] = "http://pdns.test:8081"
os.environ["PDNS_AUTH_API_KEY"] = secrets.token_urlsafe(16)
os.environ["SECRET_KEY"] = secrets.token_urlsafe(32)
os.environ["RATE_LIMIT_ENABLED"] = "false"

# The settings read ".env" from the working directory: import the app from the
# empty data directory so the developer's .env is ignored.
_cwd = os.getcwd()
os.chdir(_DATA_DIR)
try:
    import app.main  # noqa: E402, F401
finally:
    os.chdir(_cwd)

from fastapi.testclient import TestClient  # noqa: E402

from app.database import async_session  # noqa: E402
from app.models.account import Account, UserAccount, ZoneRole  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services import admin_service  # noqa: E402


def add_member(client: TestClient, account_name: str, role: ZoneRole) -> User:
    """Create a user holding ``role`` on ``account_name`` (created if missing).

    Runs in the event loop of the started ``client``, like the application.
    """

    async def create() -> User:
        async with async_session() as db:
            account = await admin_service.get_account_by_name(db, account_name)
            if account is None:
                account = Account(name=account_name)
                db.add(account)
                await db.commit()
                await db.refresh(account)
            user = User(username=f"{account_name}-{role}-{secrets.token_hex(4)}")
            db.add(user)
            await db.commit()
            await db.refresh(user)
            db.add(UserAccount(user_id=user.id, account_id=account.id, role=role))  # type: ignore[arg-type]
            await db.commit()
            return user

    return client.portal.call(create)  # type: ignore[union-attr]
