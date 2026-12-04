import { Component, inject, OnInit, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { AppInfoService } from '../../core/services/app-info.service';
import { AuthService } from '../../core/services/auth.service';
import { Theme, ThemeService } from '../../core/services/theme.service';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { ProfilePasswordComponent } from './profile-password/profile-password.component';
import { ProfileTokensComponent } from './profile-tokens/profile-tokens.component';
import { ProfileTokensStore } from './profile-tokens/profile-tokens.store';

type Tab = 'info' | 'appearance' | 'password' | 'apikeys';

/** Profile page: information, appearance, password and personal access tokens. */
@Component({
  selector: 'app-profile',
  imports: [RouterLink, TranslatePipe, ProfilePasswordComponent, ProfileTokensComponent],
  providers: [ProfileTokensStore],
  templateUrl: './profile.component.html',
  styleUrl: './profile.component.css',
})
export class ProfileComponent implements OnInit {
  readonly auth = inject(AuthService);
  readonly themeService = inject(ThemeService);
  readonly appInfoSvc = inject(AppInfoService);
  private readonly translate = inject(TranslateService);
  private readonly tokens = inject(ProfileTokensStore);

  // The tab headers show how many tokens the user has, and how many expired.
  readonly keys = this.tokens.keys;
  readonly expiredKeysCount = this.tokens.expiredCount;

  // ── Tabs ──────────────────────────────────────────────────────────────────
  // A user who must change their password lands on the password tab.
  readonly activeTab = signal<Tab>(this.auth.mustChangePassword() ? 'password' : 'info');

  // ── Language ──────────────────────────────────────────────────────────────
  readonly currentLang = signal(localStorage.getItem('lang') ?? 'en');

  setLanguage(lang: string): void {
    this.translate.use(lang);
    this.currentLang.set(lang);
    localStorage.setItem('lang', lang);
  }

  // ── Themes ────────────────────────────────────────────────────────────────
  readonly themes: { value: Theme; label: string; icon: string }[] = [
    { value: 'light', label: 'Light', icon: 'bi-sun' },
    { value: 'dark', label: 'Dark', icon: 'bi-moon' },
    { value: 'auto', label: 'Auto (system)', icon: 'bi-circle-half' },
  ];

  setTheme(theme: Theme): void {
    this.themeService.setTheme(theme);
  }

  // ── Lifecycle ─────────────────────────────────────────────────────────────
  async ngOnInit(): Promise<void> {
    await this.appInfoSvc.load();
    // Personal access tokens are hidden entirely when API_KEYS_ENABLED is off:
    // the endpoints are refused, so neither the tab nor its data make sense.
    if (this.appInfoSvc.apiKeysEnabled()) {
      void this.tokens.load();
    } else if (this.activeTab() === 'apikeys') {
      this.activeTab.set('info');
    }
  }
}
