"""Tests of the health, information and update check routes."""

from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.dependencies import get_current_user
from app.main import app
from app.models.user import User
from app.services import update_service

_RELEASES = "https://github.com/cyr-ius/powerdns-ui/releases/tag/v9.9.9"


def _update_check(monkeypatch: pytest.MonkeyPatch, html_url: str) -> httpx.Response:
    """Call the update check with GitHub answering ``html_url`` for its latest release."""

    def github(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"tag_name": "v9.9.9", "html_url": html_url})

    real_client: Callable[..., httpx.AsyncClient] = httpx.AsyncClient
    monkeypatch.setattr(
        update_service.httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(github), **kwargs),
    )
    update_service.clear_cache()
    app.dependency_overrides[get_current_user] = lambda: User(id=1, username="user")
    try:
        with TestClient(app) as client:
            return client.get("/api/update-check")
    finally:
        app.dependency_overrides.clear()
        update_service.clear_cache()


@pytest.mark.parametrize(
    ("html_url", "expected"),
    [
        (_RELEASES, {"enabled": True, "latest_version": "9.9.9", "url": _RELEASES}),
        # The link is shown in the interface: never another site.
        ("javascript:alert(1)", {"enabled": True, "latest_version": None, "url": None}),
    ],
)
def test_update_check_relays_the_latest_release(
    monkeypatch: pytest.MonkeyPatch, html_url: str, expected: dict[str, object]
) -> None:
    """The backend asks GitHub and only returns a release page of the project."""
    response = _update_check(monkeypatch, html_url)
    assert response.status_code == 200
    assert response.json() == expected


def test_update_check_can_be_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    """With UPDATE_CHECK_ENABLED=false, GitHub is never called."""
    monkeypatch.setattr(settings, "update_check_enabled", False)
    response = _update_check(monkeypatch, "unused")
    assert response.json() == {"enabled": False, "latest_version": None, "url": None}


def test_update_check_requires_authentication() -> None:
    """The server does not relay calls to GitHub for anonymous clients."""
    with TestClient(app) as client:
        assert client.get("/api/update-check").status_code == 401
