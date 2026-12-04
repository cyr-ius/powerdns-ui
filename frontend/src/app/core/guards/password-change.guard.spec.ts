import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import {
  ActivatedRouteSnapshot,
  provideRouter,
  Router,
  RouterStateSnapshot,
  UrlTree,
} from '@angular/router';
import { AuthService } from '../services/auth.service';
import { passwordChangeGuard } from './password-change.guard';

describe('passwordChangeGuard', () => {
  const run = (url: string): boolean | UrlTree =>
    TestBed.runInInjectionContext(
      () =>
        passwordChangeGuard({} as ActivatedRouteSnapshot, { url } as RouterStateSnapshot) as
          boolean | UrlTree
    );

  const setUp = (mustChange: boolean): void => {
    // jsdom does not implement matchMedia, read by ThemeService (injected by AuthService).
    Object.defineProperty(window, 'matchMedia', {
      configurable: true,
      writable: true,
      value: () => ({ matches: false, addEventListener: () => undefined }),
    });
    TestBed.configureTestingModule({
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    });
    const auth = TestBed.inject(AuthService);
    vi.spyOn(auth, 'mustChangePassword').mockReturnValue(mustChange);
  };

  it('redirects to the profile while the password must be changed', () => {
    setUp(true);
    const result = run('/zones');
    expect(TestBed.inject(Router).serializeUrl(result as UrlTree)).toBe('/profile');
    expect(run('/profile')).toBe(true);
  });

  it('lets the navigation through otherwise', () => {
    setUp(false);
    expect(run('/zones')).toBe(true);
  });
});
