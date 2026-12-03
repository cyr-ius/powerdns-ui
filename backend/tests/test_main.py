"""Tests of the Angular SPA serving."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main
from app.main import app as fastapi_app
from app.utils import resolve_safe_path


@pytest.mark.parametrize(
    ("path", "cache_control"),
    [
        # Same URL across releases: a stale copy mixes old translations and new code.
        ("i18n/en.json", "no-cache"),
        ("zones/example.com", "no-cache"),
        ("main-B5zA5YFy.js", "public, max-age=31536000, immutable"),
    ],
)
def test_spa_cache_control(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, path: str, cache_control: str
) -> None:
    """Hashed bundles are cached for good, the other files are revalidated."""
    (tmp_path / "i18n").mkdir()
    (tmp_path / "i18n" / "en.json").write_text("{}")
    (tmp_path / "main-B5zA5YFy.js").write_text("")
    (tmp_path / "index.html").write_text("<html></html>")
    monkeypatch.setattr(app.main, "_FRONTEND_DIST", tmp_path)
    monkeypatch.setattr(app.main, "_FRONTEND_INDEX", tmp_path / "index.html")

    with TestClient(fastapi_app) as client:
        response = client.get(f"/{path}")

    assert response.status_code == 200
    assert response.headers["cache-control"] == cache_control


@pytest.mark.parametrize(
    "path",
    ["../secret.txt", "..%2fsecret.txt", "%2e%2e/secret.txt", "dist/../../secret.txt"],
)
def test_spa_blocks_path_traversal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, path: str
) -> None:
    """A path that leaves the frontend directory falls back to index.html."""
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>index</html>")
    (tmp_path / "secret.txt").write_text("top secret")
    monkeypatch.setattr(app.main, "_FRONTEND_DIST", dist)
    monkeypatch.setattr(app.main, "_FRONTEND_INDEX", dist / "index.html")

    with TestClient(fastapi_app) as client:
        response = client.get(f"/{path}")

    assert response.status_code == 200
    assert "top secret" not in response.text
    assert response.text == "<html>index</html>"


def test_resolve_safe_path_rejects_outside_root(tmp_path: Path) -> None:
    """resolve_safe_path refuses an absolute path, a parent path and the root itself."""
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "main.js").write_text("")
    (tmp_path / "secret.txt").write_text("")

    assert resolve_safe_path("main.js", dist) == dist / "main.js"
    assert resolve_safe_path("../secret.txt", dist) is None
    assert resolve_safe_path(str(tmp_path / "secret.txt"), dist) is None
    assert resolve_safe_path(".", dist) is None
    assert resolve_safe_path("", dist) is None


def test_initial_admin_has_no_password_and_must_change_it() -> None:
    """The initial admin gets no password at startup: the CLI sets it, never the logs."""
    from app.config import settings
    from app.database import async_session
    from app.services.auth_service import get_user_by_username

    async def read_admin() -> tuple[str | None, bool]:
        async with async_session() as db:
            admin = await get_user_by_username(db, settings.admin_username)
            assert admin is not None
            return admin.hashed_password, admin.must_change_password

    with TestClient(fastapi_app) as client:
        hashed_password, must_change = client.portal.call(read_admin)  # type: ignore[union-attr]
    assert hashed_password is None
    assert must_change is True
