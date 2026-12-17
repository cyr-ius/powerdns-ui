import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';

export interface AppInfo {
  version: string;
  github: string;
  github_repository: string;
  issues_url: string;
  swagger_enabled: boolean;
  docs_url: string | null;
  health_url: string;
  api_keys_enabled: boolean;
  documentation_url: string;
  update_check_enabled: boolean;
}

/** Latest release, as relayed by the backend from GitHub. */
export interface UpdateCheck {
  enabled: boolean;
  latest_version: string | null;
  url: string | null;
}

export interface GithubRelease {
  tag_name: string;
  html_url: string;
  name: string;
}

/** Upgrade asked by PowerDNS (security-status), with its advisory; admins only. */
export interface PdnsSecurity {
  level: 'recommended' | 'mandatory';
  message: string | null;
  url: string | null;
}

export interface PdnsStatus {
  connected: boolean;
  version: string | null;
  url: string | null;
  security: PdnsSecurity | null;
}

export interface HealthStatus {
  status: string;
  app: string;
  version: string;
}

@Injectable({ providedIn: 'root' })
export class AppInfoService {
  private readonly http = inject(HttpClient);

  readonly appInfo = signal<AppInfo | null>(null);
  readonly latestRelease = signal<GithubRelease | null>(null);
  readonly releaseCheckDone = signal(false);

  readonly health = signal<HealthStatus | null>(null);
  readonly healthChecking = signal(false);
  readonly healthy = computed(() => this.health()?.status === 'healthy');
  readonly pdnsStatus = signal<PdnsStatus | null>(null);
  readonly pdnsSecurity = computed(() => this.pdnsStatus()?.security ?? null);

  // Personal access tokens are hidden entirely when the backend disables them.
  readonly apiKeysEnabled = computed(() => this.appInfo()?.api_keys_enabled ?? false);
  readonly swaggerEnabled = computed(() => this.appInfo()?.swagger_enabled ?? false);
  readonly updateCheckEnabled = computed(() => this.appInfo()?.update_check_enabled ?? false);

  readonly updateAvailable = computed(() => {
    const info = this.appInfo();
    const latest = this.latestRelease();
    if (!info || !latest) return false;
    return latest.tag_name.replace(/^v/, '') !== info.version;
  });

  private inFlight: Promise<void> | null = null;

  /** Fetch the metadata once; a failed attempt is retried by the next caller. */
  async load(): Promise<void> {
    if (this.appInfo()) return;
    this.inFlight ??= this.fetch().finally(() => (this.inFlight = null));
    await this.inFlight;
  }

  private async fetch(): Promise<void> {
    try {
      const info = await firstValueFrom(this.http.get<AppInfo>('/api/info'));
      this.appInfo.set(info);
      if (info.update_check_enabled) {
        try {
          // The backend asks GitHub (through the configured proxy) and caches the answer.
          const check = await firstValueFrom(this.http.get<UpdateCheck>('/api/update-check'));
          if (check.latest_version && check.url) {
            this.latestRelease.set({
              tag_name: check.latest_version,
              html_url: check.url,
              name: check.latest_version,
            });
          }
        } catch {
          // GitHub unreachable or rate limited: no release shown
        }
      }
    } catch {
      // backend unavailable — appInfo stays null so a later view retries
    } finally {
      this.releaseCheckDone.set(true);
    }
  }

  /** Probe the health endpoint and the PowerDNS API; a failure leaves the status null, reported as down. */
  async checkHealth(): Promise<void> {
    this.healthChecking.set(true);
    try {
      await Promise.all([this.fetchHealth(), this.fetchPdnsStatus()]);
    } finally {
      this.healthChecking.set(false);
    }
  }

  private async fetchHealth(): Promise<void> {
    try {
      this.health.set(await firstValueFrom(this.http.get<HealthStatus>('/api/health')));
    } catch {
      this.health.set(null);
    }
  }

  private async fetchPdnsStatus(): Promise<void> {
    try {
      this.pdnsStatus.set(await firstValueFrom(this.http.get<PdnsStatus>('/api/server/status')));
    } catch {
      this.pdnsStatus.set(null);
    }
  }
}
