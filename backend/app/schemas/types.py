"""Bounded field types shared by the request schemas.

Every value a client sends has a maximum size: an unbounded string or list
lets one request use the memory and the CPU of the server.
"""

from typing import Annotated

from pydantic import Field, StringConstraints

# ── Strings ───────────────────────────────────────────────────────────────────
# Same lengths as the database columns where there is one.
Username = Annotated[str, StringConstraints(max_length=50)]
# Checked again in bytes by the password policy (bcrypt reads 72 bytes at most).
Password = Annotated[str, StringConstraints(max_length=1024)]
Name = Annotated[str, StringConstraints(max_length=100)]
Email = Annotated[str, StringConstraints(max_length=254)]
Text = Annotated[str, StringConstraints(max_length=1000)]
Url = Annotated[str, StringConstraints(max_length=2048)]
Secret = Annotated[str, StringConstraints(max_length=4096)]
# A host name or an IP address.
Host = Annotated[str, StringConstraints(max_length=253)]
# A DNS name, with its final dot, or a zone id.
DnsName = Annotated[str, StringConstraints(max_length=255)]
# The name of a zone to create: the characters PowerDNS accepts in one. An escape
# ("\097" for "a") is refused: PowerDNS decodes it after our checks on the name.
ZoneName = Annotated[str, StringConstraints(max_length=255, pattern=r"^[A-Za-z0-9._/-]+$")]
# A record type name (A, TXT, LUA...): same length as the record_type column.
RecordTypeName = Annotated[str, StringConstraints(max_length=20)]
# The content of one record; TXT and LUA records can be long.
RecordContent = Annotated[str, StringConstraints(max_length=65535)]
# A keyword: zone kind, change type, algorithm, protocol, facility...
Keyword = Annotated[str, StringConstraints(max_length=64)]

# ── Numbers ───────────────────────────────────────────────────────────────────
Port = Annotated[int, Field(ge=1, le=65535)]
Ttl = Annotated[int, Field(ge=0, le=2_147_483_647)]

# ── List sizes ────────────────────────────────────────────────────────────────
MAX_SMALL_LIST = 100
MAX_LIST = 1000
# A zone can hold many records: one PATCH may replace all of them.
MAX_RECORDS = 10_000
