import { TestBed } from '@angular/core/testing';
import { provideTranslateService } from '@ngx-translate/core';
import { AdminService } from '../../../core/services/admin.service';
import { OidcSettings } from '../../../shared/models/admin.model';
import { AdminOidcComponent } from './oidc.component';

const STORED: OidcSettings = {
  enabled: true,
  client_id: 'powerdns-ui',
  client_secret: '',
  client_secret_set: true,
  discovery_url: 'https://idp.example.test/.well-known/openid-configuration',
  redirect_uri: 'https://dns.example.test/api/auth/oidc/callback',
  scopes: 'openid email profile',
  local_login_disabled: false,
  post_logout_redirect_uri: '',
};

async function setup(settings: OidcSettings) {
  const saved: OidcSettings[] = [];
  const admin = {
    getOidcSettings: async () => settings,
    updateOidcSettings: async (data: OidcSettings) => {
      saved.push(data);
      return settings;
    },
  };
  TestBed.configureTestingModule({
    imports: [AdminOidcComponent],
    providers: [
      provideTranslateService({ lang: 'en' }),
      { provide: AdminService, useValue: admin },
    ],
  });
  const fixture = TestBed.createComponent(AdminOidcComponent);
  await fixture.componentInstance.ngOnInit();
  return { component: fixture.componentInstance, saved };
}

describe('AdminOidcComponent', () => {
  it('keeps a stored secret: the form is valid with an empty secret', async () => {
    const { component, saved } = await setup(STORED);

    expect(component.oidcForm.client_secret().valid()).toBe(true);
    await component.onSave();
    expect(saved).toHaveLength(1);
    expect(saved[0].client_secret).toBe('');
  });

  it('requires a secret when none is stored', async () => {
    const { component, saved } = await setup({ ...STORED, client_secret_set: false });

    expect(component.oidcForm.client_secret().valid()).toBe(false);
    await component.onSave();
    expect(saved).toHaveLength(0);
  });
});
