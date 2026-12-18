export interface AuditLog {
  id: number;
  username: string;
  user_id: number | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: string | null;
  ip_address: string | null;
  status: string;
  created_at: string;
}

export interface SyslogSettings {
  enabled: boolean;
  host: string;
  port: number;
  protocol: 'udp' | 'tcp';
  facility: string;
  app_name: string;
}

export interface PdnsLogEntry {
  raw: string;
  count: number;
  timestamp: string | null;
  /** Full date of the line (ISO 8601, UTC), when PowerDNS gives one. */
  date: string | null;
  prio: string | null;
  subsystem: string | null;
  message: string;
  fields: Record<string, string>;
}

export interface SmtpSettings {
  enabled: boolean;
  host: string;
  port: number;
  username: string;
  /** Write-only: always empty when read; password_set tells if one is stored. */
  password: string;
  password_set: boolean;
  from_email: string;
  recipient_email: string;
  use_tls: boolean;
  use_starttls: boolean;
  alert_actions: string[];
  alert_resources: string[];
  alert_statuses: string[];
  /** Fields pinned by environment variables — rendered read-only. */
  env_locked?: string[];
}

export interface SmtpTestResult {
  sent: boolean;
  recipient: string;
}
