import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { disabled, form, FormField, required, submit } from '@angular/forms/signals';
import { AdminService } from '../../../core/services/admin.service';
import { OidcSettings } from '../../../shared/models/admin.model';
import { TranslatePipe } from '@ngx-translate/core';

@Component({
  selector: 'app-admin-oidc',
  imports: [FormField, TranslatePipe],
  templateUrl: './oidc.component.html',
  styleUrl: './oidc.component.css',
})
export class AdminOidcComponent implements OnInit {
  private readonly adminService = inject(AdminService);

  readonly isLoading = signal(true);
  readonly success = signal(false);
  readonly error = signal<string | null>(null);

  private readonly defaultCfg: OidcSettings = {
    enabled: false,
    client_id: '',
    client_secret: '',
    client_secret_set: false,
    discovery_url: '',
    redirect_uri: '',
    scopes: 'openid email profile',
    local_login_disabled: false,
    post_logout_redirect_uri: '',
  };

  readonly oidcConfig = signal(this.defaultCfg);

  /** Fields pinned by environment variables; the backend ignores changes to them. */
  readonly envLocked = computed(() => this.oidcConfig().env_locked ?? []);

  readonly oidcForm = form(this.oidcConfig, p => {
    required(p.client_id, { message: 'The client_id is required' });
    // A stored secret is never sent back: an empty field keeps it.
    required(p.client_secret, {
      message: 'The client_secret is required',
      when: ({ valueOf }) => valueOf(p.client_secret_set) !== true,
    });
    required(p.discovery_url, { message: 'The discovery URL is required' });
    required(p.redirect_uri, { message: 'The redirect URI is required' });
    disabled(p.local_login_disabled, ({ valueOf }) => valueOf(p.enabled) !== true);
  });

  async ngOnInit(): Promise<void> {
    try {
      this.oidcConfig.set(await this.adminService.getOidcSettings());
    } catch {
      this.error.set('Impossible to load OIDC configuration.');
    } finally {
      this.isLoading.set(false);
    }
  }

  async onSave(): Promise<void> {
    submit(this.oidcForm, async () => {
      this.success.set(false);
      this.error.set(null);
      try {
        await this.adminService.updateOidcSettings(this.oidcConfig());
        this.success.set(true);
      } catch (err: unknown) {
        const detail = (err as { error?: { detail?: string } })?.error?.detail;
        this.error.set(detail ?? 'Error occurred while saving');
      }
    });
  }
}
