"""Tests of the pagination of the lists relayed from PowerDNS."""

import secrets
from collections.abc import Iterator
from typing import Literal

import httpx
import pytest
from fastapi import Response
from fastapi.testclient import TestClient

from app.dependencies import get_current_user
from app.main import app
from app.models.account import ZoneRole
from app.models.user import User
from app.pagination import TOTAL_COUNT_HEADER, PageParams, by_name, number_of, paginate
from app.services import pdns_service
from tests.conftest import add_member

_ITEMS = [{"name": n} for n in ("delta.test.", "Alpha.test.", "charlie.test.", "bravo.test.")]


def _page(offset: int = 0, limit: int | None = None, q: str | None = None) -> tuple[list[str], str]:
    """Paginate the sample items and return their names and the total header."""
    response = Response()
    items = paginate(_ITEMS, PageParams(offset, limit, q), response, by_name)
    return [str(i["name"]) for i in items], response.headers[TOTAL_COUNT_HEADER]


def test_without_limit_every_item_is_returned_sorted() -> None:
    """Without limit the whole list comes back, sorted by name, case ignored."""
    assert _page() == (["Alpha.test.", "bravo.test.", "charlie.test.", "delta.test."], "4")


def test_offset_and_limit_select_a_page() -> None:
    """The page is taken after sorting; the total counts every item."""
    assert _page(offset=1, limit=2) == (["bravo.test.", "charlie.test."], "4")
    assert _page(offset=10, limit=2) == ([], "4")


@pytest.mark.parametrize(
    ("sort", "order", "expected"),
    [
        (None, "desc", ["delta.test.", "charlie.test.", "bravo.test.", "Alpha.test."]),
        ("rank", "asc", ["bravo.test.", "delta.test.", "Alpha.test.", "charlie.test."]),
        ("rank", "desc", ["Alpha.test.", "charlie.test.", "bravo.test.", "delta.test."]),
    ],
)
def test_sort_and_order_apply_before_paging(
    sort: str | None, order: Literal["asc", "desc"], expected: list[str]
) -> None:
    """A column sorts every item, not just the page; equal values stay in name order."""
    items = [{**item, "rank": rank} for item, rank in zip(_ITEMS, (1, 2, 2, 1), strict=True)]
    response = Response()
    page = PageParams(0, None, None, sort, order)
    result = paginate(items, page, response, by_name, {"rank": number_of("rank")})
    assert [i["name"] for i in result] == expected


def test_q_filters_before_paging_and_counting() -> None:
    """The filter ignores case, and the total counts the matching items only."""
    assert _page(q="HA", limit=1) == (["Alpha.test."], "2")  # Alpha, charlie
    assert _page(q="zzz") == ([], "0")


@pytest.fixture
def zones_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, str]]:
    """Return a client whose PowerDNS holds 3 zones of an account and 2 of another."""
    account = f"page-{secrets.token_hex(4)}"
    zones = [(f"z{i}.test.", account) for i in range(3)] + [
        (f"other{i}.test.", "other-account") for i in range(2)
    ]

    def pdns(request: httpx.Request) -> httpx.Response:
        """Answer the zone list."""
        return httpx.Response(
            200,
            json=[{"id": z, "name": z, "kind": "Native", "account": a} for z, a in zones],
        )

    with TestClient(app) as client:
        monkeypatch.setattr(
            pdns_service,
            "_client",
            httpx.AsyncClient(base_url="http://pdns.test", transport=httpx.MockTransport(pdns)),
        )
        yield client, account
    app.dependency_overrides.clear()


def test_zone_list_total_only_counts_the_zones_of_the_user(
    zones_client: tuple[TestClient, str],
) -> None:
    """A non-admin's page and total only cover their zones: no count of other accounts leaks."""
    client, account = zones_client
    user = add_member(client, account, ZoneRole.viewer)
    app.dependency_overrides[get_current_user] = lambda: user

    response = client.get("/api/zones", params={"limit": 2})
    assert response.status_code == 200
    assert response.headers[TOTAL_COUNT_HEADER] == "3"
    assert [z["name"] for z in response.json()] == ["z0.test.", "z1.test."]

    rest = client.get("/api/zones", params={"offset": 2, "limit": 2})
    assert [z["name"] for z in rest.json()] == ["z2.test."]


def test_zone_list_without_limit_is_unchanged_for_clients(
    zones_client: tuple[TestClient, str],
) -> None:
    """Without pagination parameters a super admin still gets every zone."""
    client, _ = zones_client
    app.dependency_overrides[get_current_user] = lambda: User(id=1, username="root", is_admin=True)

    response = client.get("/api/zones")
    assert response.headers[TOTAL_COUNT_HEADER] == "5"
    assert len(response.json()) == 5
    filtered = client.get("/api/zones", params={"q": "OTHER"})
    assert [z["name"] for z in filtered.json()] == ["other0.test.", "other1.test."]
    by_kind = client.get("/api/zones", params={"sort": "name", "order": "desc", "limit": 2})
    assert [z["name"] for z in by_kind.json()] == ["z2.test.", "z1.test."]


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 1001},
        {"offset": -1},
        {"q": "x" * 256},
        {"sort": "account"},
        {"sort": "name", "order": "up"},
    ],
)
def test_pagination_parameters_are_bounded(
    zones_client: tuple[TestClient, str], params: dict[str, object]
) -> None:
    """A page size over 1000, a negative offset, a long filter or an unknown sort is refused."""
    client, _ = zones_client
    app.dependency_overrides[get_current_user] = lambda: User(id=1, username="root", is_admin=True)
    assert client.get("/api/zones", params=params).status_code == 422
