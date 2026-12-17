import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { LogoutResponse, OidcConfig, User } from '../../shared/models/auth.model';
import { ThemeService } from './theme.service';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);
  private readonly router = inject(Router);
  private readonly theme = inject(ThemeService);

  // The session JWT lives in an HttpOnly cookie set by the backend and is never
  // accessible to JavaScript. Auth state is derived from the loaded user.
  private readonly _user = signal<User | null>(null);
  private readonly _oidcConfig = signal<OidcConfig | null>(null);

  readonly isAuthenticated = computed(() => !!this._user());
  readonly currentUser = computed(() => this._user());
  readonly isAdmin = computed(() => this._user()?.is_admin ?? false);
  /** Super admin or admin of at least one account (zone-level administration). */
  readonly isZoneAdmin = computed(
    () => (this._user()?.is_admin || this._user()?.is_account_admin) ?? false
  );
  readonly isAcmeCreator = computed(() => this.isZoneAdmin());
  readonly mustChangePassword = computed(() => this._user()?.must_change_password ?? false);
  readonly oidcConfig = computed(() => this._oidcConfig());
  readonly sessionExpired = signal(false);

  /** Restore the session on startup from the HttpOnly cookie, if present. */
  async bootstrap(): Promise<void> {
    try {
      this.setUser(await firstValueFrom(this.http.get<User>('/api/auth/me')));
    } catch {
      this._user.set(null);
    }
  }

  async login(username: string, password: string): Promise<void> {
    // The backend sets the auth cookie on this response; we only fetch the user.
    await firstValueFrom(this.http.post<void>('/api/auth/login', { username, password }));
    await this.fetchCurrentUser();
  }

  async fetchCurrentUser(): Promise<void> {
    this.setUser(await firstValueFrom(this.http.get<User>('/api/auth/me')));
  }

  /** Keep the loaded user and apply the theme they chose. */
  private setUser(user: User): void {
    this._user.set(user);
    this.theme.useTheme(user.theme);
  }

  async loadOidcConfig(): Promise<void> {
    const config = await firstValueFrom(this.http.get<OidcConfig>('/api/auth/config'));
    this._oidcConfig.set(config);
  }

  async loginWithOidc(): Promise<void> {
    const resp = await firstValueFrom(
      this.http.get<{ authorization_url: string }>('/api/auth/oidc/login')
    );
    window.location.href = resp.authorization_url;
  }

  markSessionExpired(): void {
    this._user.set(null);
    this.sessionExpired.set(true);
  }

  async logout(): Promise<void> {
    this.sessionExpired.set(false);
    let logoutUrl: string | null = null;
    try {
      const resp = await firstValueFrom(this.http.post<LogoutResponse>('/api/auth/logout', {}));
      logoutUrl = resp?.logout_url ?? null;
    } catch {
      // Ignore network errors: clearing local state is enough to log out.
    }
    this._user.set(null);
    if (logoutUrl) {
      // RP-initiated logout: the provider ends the SSO session, then redirects back.
      window.location.href = logoutUrl;
      return;
    }
    await this.router.navigate(['/login']);
  }
}
