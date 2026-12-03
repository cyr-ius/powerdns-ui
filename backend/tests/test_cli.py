"""Tests of the administration command line."""

import pytest
from fastapi.testclient import TestClient

from app import cli
from app.main import app
from app.models.account import ZoneRole
from tests.conftest import add_member


def test_reset_password_forces_a_change_before_using_the_api(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    """The generated password is printed, never logged, and must be changed first."""
    with TestClient(app) as client:
        user = add_member(client, "cli", ZoneRole.viewer)

    assert cli.main(["reset-password", user.username]) == cli.EXIT_OK
    password = capsys.readouterr().out.splitlines()[0].rsplit(": ", 1)[1]
    assert password not in caplog.text

    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login", json={"username": user.username, "password": password}
        )
        assert login.status_code == 204
        assert client.get("/api/auth/me").json()["must_change_password"] is True
        assert client.get("/api/tokens").status_code == 403

        changed = client.put(
            "/api/auth/change-password",
            json={"current_password": password, "new_password": "Own-Password-42"},
        )
        assert changed.status_code == 204
        assert client.get("/api/tokens").status_code == 200


def test_reset_password_of_an_unknown_user_fails(capsys: pytest.CaptureFixture[str]) -> None:
    """An unknown user is reported on stderr with a non-zero exit code."""
    assert cli.main(["reset-password", "nobody-here"]) == cli.EXIT_ERROR
    assert "Unknown user" in capsys.readouterr().err
