import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import {
  ActivatedRouteSnapshot,
  provideRouter,
  Router,
  RouterStateSnapshot,
  UrlTree,
} from '@angular/router';
import { AuthService } from '../services/auth.service';
import { adminGuard } from './admin.guard';

describe('adminGuard', () => {
  const run = (admin: boolean): boolean | UrlTree => {
    // jsdom does not implement matchMedia, read by ThemeService (injected by AuthService).
    Object.defineProperty(window, 'matchMedia', {
      configurable: true,
      writable: true,
      value: () => ({ matches: false, addEventListener: () => undefined }),
    });
    TestBed.configureTestingModule({
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    });
    vi.spyOn(TestBed.inject(AuthService), 'isAdmin').mockReturnValue(admin);
    return TestBed.runInInjectionContext(
      () => adminGuard({} as ActivatedRouteSnapshot, {} as RouterStateSnapshot) as boolean | UrlTree
    );
  };

  it('sends a non-admin back to the zones', () => {
    const result = run(false);
    expect(TestBed.inject(Router).serializeUrl(result as UrlTree)).toBe('/zones');
  });

  it('lets an admin through', () => {
    expect(run(true)).toBe(true);
  });
});
