"""Zone files: parse an uploaded zone file and replace the records of a zone with it."""

from typing import Any

import dns.name
import dns.rdatatype
import dns.zone

from app.services.pdns_service import pdns_request

_SERVER = "/servers/localhost"

# $GENERATE is refused: one line of it writes any number of records.
_ALLOWED_DIRECTIVES = ("$ORIGIN", "$TTL")

# Managed by PowerDNS: an import never touches them.
_PROTECTED_TYPES = ("SOA", "NS")


def parse_zone_file(zone_name: str, content: str) -> list[dict[str, Any]]:
    """Parse a zone file into PowerDNS RRsets.

    Raises dns.exception.DNSException when the file is not a valid zone file.
    """
    origin = dns.name.from_text(zone_name)
    zone = dns.zone.from_text(
        content, origin=origin, check_origin=False, allow_directives=_ALLOWED_DIRECTIVES
    )
    rrsets = []
    for rel_name, node in zone.nodes.items():
        fqdn = str(rel_name.derelativize(origin))
        for rdataset in node.rdatasets:
            rrsets.append(
                {
                    "name": fqdn,
                    "type": dns.rdatatype.to_text(rdataset.rdtype),
                    "ttl": rdataset.ttl,
                    "records": [{"content": r.to_text(), "disabled": False} for r in rdataset],
                }
            )
    return rrsets


def written_types(imported_rrsets: list[dict[str, Any]]) -> set[str]:
    """Return the record types an import writes: SOA and NS are left alone."""
    return {r["type"] for r in imported_rrsets if r["type"] not in _PROTECTED_TYPES}


async def replace_zone_records(zone_id: str, imported_rrsets: list[dict[str, Any]]) -> None:
    """Replace the RRsets of a zone with the imported ones, SOA and NS excepted.

    Raises httpx.HTTPStatusError when PowerDNS refuses a call.
    """
    current_zone = await pdns_request("GET", f"{_SERVER}/zones/{zone_id}")
    safe_rrsets = [r for r in imported_rrsets if r["type"] not in _PROTECTED_TYPES]
    imported_keys = {(r["name"], r["type"]) for r in safe_rrsets}
    patch: list[dict[str, Any]] = [{"changetype": "REPLACE", **r} for r in safe_rrsets]
    for rrset in current_zone.get("rrsets", []):
        if rrset["type"] in _PROTECTED_TYPES:
            continue
        if (rrset["name"], rrset["type"]) not in imported_keys:
            patch.append({"changetype": "DELETE", "name": rrset["name"], "type": rrset["type"]})
    await pdns_request("PATCH", f"{_SERVER}/zones/{zone_id}", json={"rrsets": patch})
