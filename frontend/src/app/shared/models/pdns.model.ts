export type ZoneRole = 'admin' | 'manager' | 'viewer';

export interface ZoneMember {
  user_id: number;
  username: string;
  email: string | null;
  role: ZoneRole;
}

export interface UserBasic {
  id: number;
  username: string;
}

interface DnsRecord {
  content: string;
  disabled: boolean;
}

export interface RRset {
  name: string;
  type: string;
  ttl: number;
  records: DnsRecord[];
  comments: unknown[];
}

/** One page of a server-side list, and the number of matching items. */
export interface Page<T> {
  items: T[];
  total: number;
}

/** Page asked to a paginated list: offset and limit, and a filter on the name. */
export interface PageQuery {
  offset: number;
  limit: number;
  q?: string;
  /** Column to sort by, among those the list offers; absent: the name. */
  sort?: string;
  order?: 'asc' | 'desc';
}

export interface Zone {
  id: string;
  name: string;
  kind: string;
  serial: number | null;
  dnssec: boolean;
  account: string | null;
  catalog: string | null;
  masters: string[];
}

export interface ZoneDetail extends Zone {
  rrsets: RRset[];
}

export interface ZoneCreate {
  name: string;
  kind: string;
  nameservers: string[];
  masters: string[];
  account?: string;
  catalog?: string;
  soa_edit_api?: string;
}

export interface ZoneUpdate {
  name: string;
  kind: string;
  account?: string | null;
  catalog?: string | null;
  masters?: string[];
}

interface RRsetChange {
  changetype: 'REPLACE' | 'DELETE' | 'EXTEND' | 'PRUNE';
  name: string;
  type: string;
  ttl?: number;
  records?: DnsRecord[];
}

export interface PatchRRsets {
  rrsets: RRsetChange[];
}

// ── Metadata ──────────────────────────────────────────────────────────────────

export interface Metadata {
  kind: string;
  metadata: string[];
}

// ── CryptoKeys ────────────────────────────────────────────────────────────────

export interface CryptoKey {
  id: number;
  keytype: string;
  active: boolean;
  published: boolean;
  dnskey: string | null;
  ds: string[] | null;
  cds: string[] | null;
  algorithm: string | null;
  bits: number | null;
}

export interface CryptoKeyCreate {
  keytype: string;
  active: boolean;
  published?: boolean;
  algorithm?: string;
  bits?: number;
}

export interface CryptoKeyUpdate {
  active?: boolean;
  published?: boolean;
}

// ── TSIG Keys ─────────────────────────────────────────────────────────────────

export interface TsigKey {
  id: string;
  name: string;
  algorithm: string;
  key: string | null;
  type: string | null;
}

export interface TsigKeyCreate {
  name: string;
  algorithm: string;
  key?: string;
}

// ── Search ────────────────────────────────────────────────────────────────────

export interface SearchResult {
  name: string;
  object_type: 'zone' | 'record' | 'comment';
  zone_id?: string;
  zone?: string;
  type?: string;
  content?: string;
  disabled?: boolean;
  ttl?: number;
}

// ── Statistics ────────────────────────────────────────────────────────────────

export interface SimpleStatisticItem {
  name?: string;
  value?: string;
}

export interface StatisticItem {
  name?: string;
  type?: string;
  value?: string | SimpleStatisticItem[];
  size?: number;
}

// ── Cache ─────────────────────────────────────────────────────────────────────

export interface CacheFlushResult {
  count?: number;
  result?: string;
}

// ── Server ────────────────────────────────────────────────────────────────────

export interface ConfigSetting {
  name: string;
  type?: string;
  value?: string;
}

export interface ServerInfo {
  type?: string;
  id?: string;
  daemon_type?: string;
  version?: string;
  url?: string;
}

// ── Autoprimaries ─────────────────────────────────────────────────────────────

export interface Autoprimary {
  ip: string;
  nameserver: string;
  account?: string | null;
}

// ── Networks ──────────────────────────────────────────────────────────────────

export interface Network {
  network: string;
  view: string;
}

// ── Views ─────────────────────────────────────────────────────────────────────

/** A view and the number of zones it serves. */
export interface ViewSummary {
  name: string;
  zoneCount: number;
}

// ── Zone checks ──────────────────────────────────────────────────────────────

interface SoaNsResult {
  ns: string;
  ip: string | null;
  serial: number | null;
  status: 'synced' | 'outdated' | 'ahead' | 'error';
  error: string | null;
}

export interface SoaCheckResult {
  zone: string;
  authoritative_serial: number | null;
  nameservers: SoaNsResult[];
}

type EmailCheckStatus = 'ok' | 'warning' | 'error' | 'missing' | 'revoked' | 'invalid';

interface SpfResult {
  status: EmailCheckStatus;
  record: string | null;
  details: string;
}

interface DmarcResult {
  status: EmailCheckStatus;
  record: string | null;
  policy: 'none' | 'quarantine' | 'reject' | null;
  details: string;
}

interface DkimSelectorResult {
  selector: string;
  status: EmailCheckStatus;
  record: string;
  details: string;
}

export interface EmailCheckResult {
  zone: string;
  spf: SpfResult;
  dmarc: DmarcResult;
  dkim: DkimSelectorResult[];
}
