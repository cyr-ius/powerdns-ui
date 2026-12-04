import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { User } from '../../shared/models/auth.model';
import { AuthService } from './auth.service';
import { ThemeService } from './theme.service';

const USER: User = {
  id: 1,
  username: 'alice',
  email: null,
  is_active: true,
  is_oidc: false,
  is_admin: false,
  is_account_admin: false,
  must_change_password: false,
  theme: 'dark',
};

describe('AuthService', () => {
  let auth: AuthService;
  let backend: HttpTestingController;

  beforeEach(() => {
    // jsdom does not implement matchMedia, read by ThemeService.
    Object.defineProperty(window, 'matchMedia', {
      configurable: true,
      writable: true,
      value: () => ({ matches: false, addEventListener: () => undefined }),
    });
    localStorage.clear();
    TestBed.configureTestingModule({
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    });
    auth = TestBed.inject(AuthService);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  it('restores the session and the theme of the user on startup', async () => {
    const restoring = auth.bootstrap();
    backend.expectOne('/api/auth/me').flush(USER);
    await restoring;

    expect(auth.isAuthenticated()).toBe(true);
    expect(TestBed.inject(ThemeService).theme()).toBe('dark');
  });

  it('starts logged out without a session', async () => {
    const restoring = auth.bootstrap();
    backend.expectOne('/api/auth/me').flush(null, { status: 401, statusText: 'Unauthorized' });
    await restoring;

    expect(auth.isAuthenticated()).toBe(false);
  });

  it('logs out locally even when the backend is unreachable', async () => {
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigate').mockResolvedValue(true);
    const restoring = auth.bootstrap();
    backend.expectOne('/api/auth/me').flush(USER);
    await restoring;

    const leaving = auth.logout();
    backend.expectOne('/api/auth/logout').error(new ProgressEvent('error'));
    await leaving;

    expect(auth.isAuthenticated()).toBe(false);
    expect(navigate).toHaveBeenCalledWith(['/login']);
  });
});
