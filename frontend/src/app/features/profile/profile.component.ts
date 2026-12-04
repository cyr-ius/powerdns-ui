import { DatePipe } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { form, FormField, required, submit, validate } from '@angular/forms/signals';
import { RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { AppInfoService } from '../../core/services/app-info.service';
import { AuthService } from '../../core/services/auth.service';
import { ServerService } from '../../core/services/server.service';
import { PersonalAccessToken, TokensService } from '../../core/services/tokens.service';
import { Theme, ThemeService } from '../../core/services/theme.service';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { PasswordPolicyComponent } from '../../shared/components/password-policy/password-policy.component';
import { passwordMeetsPolicy } from '../../shared/utils/password-policy';

type Tab = 'info' | 'appearance' | 'password' | 'apikeys';

import { ModalDirective } from '../../shared/directives/modal.directive';
@Component({
  selector: 'app-profile',
  imports: [
    ModalDirective,
    DatePipe,
    RouterLink,
    FormField,
    TranslatePipe,
    PasswordPolicyComponent,
  ],
  templateUrl: './profile.component.html',
  styleUrl: './profile.component.css',
})
export class ProfileComponent implements OnInit {
  readonly auth = inject(AuthService);
  readonly themeService = inject(ThemeService);
  readonly appInfoSvc = inject(AppInfoService);
  private readonly http = inject(HttpClient);
  private readonly translate = inject(TranslateService);
  private readonly tokensSvc = inject(TokensService);
  private readonly server = inject(ServerService);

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

  // ── Password ──────────────────────────────────────────────────────────────
  readonly isChangingPassword = signal(false);
  readonly passwordSuccess = signal(false);
  readonly passwordError = signal<string | null>(null);

  readonly passwordModel = signal({
    current_password: '',
    new_password: '',
    confirm_password: '',
  });
  readonly passwordForm = form(this.passwordModel, s => {
    required(s.current_password, { message: 'PROFILE.CURRENT_PASSWORD_REQUIRED' });
    required(s.new_password, { message: 'PROFILE.NEW_PASSWORD_REQUIRED' });
    required(s.confirm_password, { message: 'PROFILE.CONFIRM_PASSWORD_REQUIRED' });
    validate(s.new_password, ({ value }) =>
      passwordMeetsPolicy(value())
        ? null
        : { kind: 'passwordPolicy', message: 'PASSWORD_POLICY.NOT_MET' }
    );
  });

  onChangePassword(): void {
    submit(this.passwordForm, async () => {
      const { current_password, new_password, confirm_password } = this.passwordModel();
      if (new_password !== confirm_password) {
        this.passwordError.set('PASSWORD_POLICY.MISMATCH');
        return;
      }
      this.isChangingPassword.set(true);
      this.passwordError.set(null);
      this.passwordSuccess.set(false);
      try {
        await firstValueFrom(
          this.http.put('/api/auth/change-password', { current_password, new_password })
        );
        this.passwordSuccess.set(true);
        this.passwordModel.set({ current_password: '', new_password: '', confirm_password: '' });
        if (this.auth.mustChangePassword()) {
          // Lifts the restriction: the guard and the API let the user through again.
          await this.auth.fetchCurrentUser();
          if (this.auth.isAdmin()) {
            void this.server.init();
          }
        }
      } catch (err: unknown) {
        const detail = (err as { error?: { detail?: string } })?.error?.detail;
        this.passwordError.set(detail ?? 'PROFILE.CHANGE_PASSWORD_ERROR');
      } finally {
        this.isChangingPassword.set(false);
      }
    });
  }

  // ── Personal Access Tokens (PAT) ──────────────────────────────────────────
  readonly keys = signal<PersonalAccessToken[]>([]);
  readonly isLoadingKeys = signal(false);
  readonly keysError = signal<string | null>(null);

  readonly showCreateModal = signal(false);
  readonly isCreating = signal(false);
  readonly createError = signal<string | null>(null);

  readonly createdKey = signal<string | null>(null);
  readonly copied = signal(false);

  /** Durations offered at creation (days); "" = unlimited. */
  readonly durationOptions: { value: string; label: string }[] = [
    { value: '7', label: 'TOKENS.DURATION_7D' },
    { value: '30', label: 'TOKENS.DURATION_30D' },
    { value: '90', label: 'TOKENS.DURATION_90D' },
    { value: '180', label: 'TOKENS.DURATION_180D' },
    { value: '365', label: 'TOKENS.DURATION_365D' },
    { value: '', label: 'TOKENS.DURATION_UNLIMITED' },
  ];

  readonly createModel = signal({ name: '', secret: '', comment: '', duration: '90' });
  readonly createForm = form(this.createModel, s => {
    required(s.name, { message: 'TOKENS.NAME_REQUIRED' });
  });

  /** Number of expired tokens among the current user's tokens. */
  readonly expiredKeysCount = computed(() => this.keys().filter(k => k.is_expired).length);

  // ── Edit modal ────────────────────────────────────────────────────────────
  readonly editingKeyData = signal<PersonalAccessToken | null>(null);
  readonly isEditing = signal(false);
  readonly editError = signal<string | null>(null);
  readonly editModel = signal({ comment: '' });
  readonly editForm = form(this.editModel, () => {});

  async loadApiKeys(): Promise<void> {
    this.isLoadingKeys.set(true);
    this.keysError.set(null);
    try {
      this.keys.set(await this.tokensSvc.listTokens());
    } catch {
      this.keysError.set('TOKENS.LOAD_ERROR');
    } finally {
      this.isLoadingKeys.set(false);
    }
  }

  openCreateModal(): void {
    this.createModel.set({ name: '', secret: '', comment: '', duration: '90' });
    this.createError.set(null);
    this.showCreateModal.set(true);
  }

  closeCreateModal(): void {
    this.showCreateModal.set(false);
  }

  closeCreatedKeyModal(): void {
    this.createdKey.set(null);
    this.copied.set(false);
  }

  onCreate(): void {
    submit(this.createForm, async () => {
      this.isCreating.set(true);
      this.createError.set(null);
      try {
        const { name, secret, comment, duration } = this.createModel();
        const created = await this.tokensSvc.createToken(
          name,
          secret.trim() || undefined,
          comment.trim() || undefined,
          duration ? Number(duration) : null
        );
        this.showCreateModal.set(false);
        this.keys.update(list => [...list, created]);
        this.createdKey.set(created.token);
      } catch {
        this.createError.set('TOKENS.CREATE_ERROR');
      } finally {
        this.isCreating.set(false);
      }
    });
  }

  async copyKey(): Promise<void> {
    const key = this.createdKey();
    if (!key) return;
    await navigator.clipboard.writeText(key);
    this.copied.set(true);
    setTimeout(() => this.copied.set(false), 2000);
  }

  openEditModal(key: PersonalAccessToken): void {
    this.editingKeyData.set(key);
    this.editModel.set({ comment: key.comment ?? '' });
    this.editError.set(null);
  }

  closeEditModal(): void {
    this.editingKeyData.set(null);
  }

  onEditKey(): void {
    submit(this.editForm, async () => {
      const key = this.editingKeyData();
      if (!key) return;
      this.isEditing.set(true);
      this.editError.set(null);
      try {
        const { comment } = this.editModel();
        const updated = await this.tokensSvc.updateToken(key.id, comment.trim() || null);
        this.keys.update(list => list.map(k => (k.id === updated.id ? updated : k)));
        this.editingKeyData.set(null);
      } catch {
        this.editError.set('TOKENS.EDIT_ERROR');
      } finally {
        this.isEditing.set(false);
      }
    });
  }

  async deleteKey(key: PersonalAccessToken): Promise<void> {
    if (!confirm(`Supprimer le jeton "${key.name}" ?`)) return;
    try {
      await this.tokensSvc.deleteToken(key.id);
      this.keys.update(list => list.filter(k => k.id !== key.id));
    } catch {
      this.keysError.set('TOKENS.DELETE_ERROR');
    }
  }

  trackById(_: number, key: PersonalAccessToken): number {
    return key.id;
  }

  // ── Lifecycle ─────────────────────────────────────────────────────────────
  async ngOnInit(): Promise<void> {
    await this.appInfoSvc.load();
    // Personal access tokens are hidden entirely when API_KEYS_ENABLED is off:
    // the endpoints are refused, so neither the tab nor its data make sense.
    if (this.appInfoSvc.apiKeysEnabled()) {
      void this.loadApiKeys();
    } else if (this.activeTab() === 'apikeys') {
      this.activeTab.set('info');
    }
  }
}
