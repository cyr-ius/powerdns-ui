from pydantic import BaseModel, Field

from app.schemas.types import (
    MAX_LIST,
    MAX_RECORDS,
    MAX_SMALL_LIST,
    DnsName,
    Host,
    Keyword,
    Name,
    RecordContent,
    RecordTypeName,
    Secret,
    Ttl,
)


class Record(BaseModel):
    content: RecordContent
    disabled: bool = False


class Comment(BaseModel):
    # Also read back from PowerDNS: as long as its comment column.
    content: RecordContent
    account: Name = ""
    modified_at: int | None = None


class RRset(BaseModel):
    name: str
    type: str
    ttl: int = 3600
    records: list[Record] = []
    comments: list[Comment] = []


class Zone(BaseModel):
    model_config = {"extra": "allow"}

    id: str
    name: str
    kind: str
    serial: int | None = None
    dnssec: bool = False
    account: str | None = None
    catalog: str | None = None
    masters: list[str] = []


class ZoneDetail(Zone):
    rrsets: list[RRset] = []


class ZoneCreate(BaseModel):
    name: DnsName
    kind: Keyword = "Native"
    nameservers: list[DnsName] = Field(default=[], max_length=MAX_SMALL_LIST)
    masters: list[Host] = Field(default=[], max_length=MAX_SMALL_LIST)
    account: Name | None = None
    catalog: DnsName | None = None
    soa_edit_api: Keyword | None = None


class ZoneUpdate(BaseModel):
    name: DnsName
    kind: Keyword
    account: Name | None = None
    catalog: DnsName | None = None
    masters: list[Host] = Field(default=[], max_length=MAX_SMALL_LIST)


class RRsetChange(BaseModel):
    changetype: Keyword
    name: DnsName
    type: RecordTypeName
    ttl: Ttl | None = None
    records: list[Record] | None = Field(default=None, max_length=MAX_RECORDS)


class PatchRRsets(BaseModel):
    rrsets: list[RRsetChange] = Field(max_length=MAX_RECORDS)


# ── Metadata ──────────────────────────────────────────────────────────────────


class Metadata(BaseModel):
    kind: Name
    metadata: list[RecordContent] = Field(default=[], max_length=MAX_LIST)


# ── CryptoKeys (DNSSEC) ───────────────────────────────────────────────────────


class CryptoKey(BaseModel):
    model_config = {"extra": "allow"}

    id: int | None = None
    keytype: str | None = None
    active: bool = True
    published: bool = True
    dnskey: str | None = None
    ds: list[str] | None = None
    cds: list[str] | None = None
    algorithm: str | None = None
    bits: int | None = None


class CryptoKeyCreate(BaseModel):
    keytype: Keyword = "ksk"
    active: bool = True
    algorithm: Keyword | None = None
    bits: int | None = Field(default=None, ge=0, le=16384)
    content: Secret | None = None


class CryptoKeyUpdate(BaseModel):
    active: bool | None = None
    published: bool | None = None


# ── TSIG Keys ─────────────────────────────────────────────────────────────────


class TsigKey(BaseModel):
    model_config = {"extra": "allow"}

    id: str | None = None
    name: str
    algorithm: str
    key: str | None = None
    type: str | None = None


class TsigKeyCreate(BaseModel):
    name: DnsName
    algorithm: Keyword
    key: Secret | None = None


class TsigKeyUpdate(BaseModel):
    name: DnsName | None = None
    algorithm: Keyword | None = None
    key: Secret | None = None


# ── Search ────────────────────────────────────────────────────────────────────


class SearchResult(BaseModel):
    model_config = {"extra": "allow"}

    name: str
    object_type: str  # "zone" | "record" | "comment"
    zone_id: str | None = None
    zone: str | None = None
    type: str | None = None
    content: str | None = None
    disabled: bool | None = None
    ttl: int | None = None


# ── Statistics ────────────────────────────────────────────────────────────────


class SimpleStatisticItem(BaseModel):
    name: str | None = None
    value: str | None = None


class StatisticItem(BaseModel):
    model_config = {"extra": "allow"}

    name: str | None = None
    type: str | None = None
    value: str | list[SimpleStatisticItem] | None = None
    size: int | None = None


# ── Cache ─────────────────────────────────────────────────────────────────────


class CacheFlushResult(BaseModel):
    count: int | None = None
    result: str | None = None


# ── Server ────────────────────────────────────────────────────────────────────


class ConfigSetting(BaseModel):
    name: str
    type: str | None = None
    value: str | None = None


class ServerInfo(BaseModel):
    model_config = {"extra": "allow"}

    type: str | None = None
    id: str | None = None
    daemon_type: str | None = None
    version: str | None = None
    url: str | None = None


class ServerStatus(BaseModel):
    """Connection state of the PowerDNS API, shown on the About page."""

    connected: bool
    version: str | None = None
    url: str | None = None  # only returned to administrators


# ── Autoprimaries ─────────────────────────────────────────────────────────────


class Autoprimary(BaseModel):
    ip: str
    nameserver: str
    account: str | None = None


class AutoprimaryCreate(BaseModel):
    ip: Host
    nameserver: DnsName
    account: Name | None = None


# ── Networks ──────────────────────────────────────────────────────────────────


class Network(BaseModel):
    network: str
    view: str


class NetworkAssign(BaseModel):
    view: Name


# ── Views ─────────────────────────────────────────────────────────────────────


class ViewZoneAdd(BaseModel):
    name: DnsName
