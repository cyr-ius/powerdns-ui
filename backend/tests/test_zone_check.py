"""Tests of the SOA serial check of the name servers of a zone."""

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from app.services import zone_check_service


def test_soa_check_only_queries_plausible_name_servers(monkeypatch: pytest.MonkeyPatch) -> None:
    """The NS records are chosen by a user: no probe of this host, few queries, no raw error."""
    addresses = {
        "self": "127.0.0.1",
        "metadata": "169.254.169.254",
        "any": "0.0.0.0",  # noqa: S104
        "lan": "10.0.0.53",
    }
    queried: list[str] = []

    async def resolve(name: str, *_args: Any, **_kwargs: Any) -> list[SimpleNamespace]:
        return [SimpleNamespace(address=addresses.get(name, "192.0.2.1"))]

    async def udp(_query: object, where: str, **_kwargs: Any) -> Any:
        queried.append(where)
        raise OSError("internal detail")

    monkeypatch.setattr(zone_check_service.dns.asyncresolver, "resolve", resolve)
    monkeypatch.setattr(zone_check_service.dns.asyncquery, "udp", udp)
    names = [*addresses, *(f"ns{i}" for i in range(100))]
    records = [{"content": f"{name}."} for name in names]
    zone = {"name": "a.test.", "rrsets": [{"type": "NS", "name": "a.test.", "records": records}]}

    result = asyncio.run(zone_check_service.soa_sync_check(zone))

    assert queried[0] == "10.0.0.53"  # a private name server is a normal setup
    assert set(queried) == {"10.0.0.53", "192.0.2.1"}
    assert len(queried) + 3 == len(result["nameservers"]) == zone_check_service.MAX_NAME_SERVERS
    assert "internal detail" not in str(result)
