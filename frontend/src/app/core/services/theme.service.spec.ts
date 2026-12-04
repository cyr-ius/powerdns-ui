import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ThemeService } from './theme.service';

describe('ThemeService', () => {
  beforeEach(() => {
    // jsdom does not implement matchMedia, read for the "auto" theme.
    Object.defineProperty(window, 'matchMedia', {
      configurable: true,
      writable: true,
      value: () => ({ matches: false, addEventListener: () => undefined }),
    });
    localStorage.clear();
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
  });

  it('remembers the chosen theme for the user, on the server', () => {
    const service = TestBed.inject(ThemeService);
    service.setTheme('dark');

    const request = TestBed.inject(HttpTestingController).expectOne('/api/auth/me/theme');
    expect(request.request.method).toBe('PUT');
    expect(request.request.body).toEqual({ theme: 'dark' });
    expect(service.theme()).toBe('dark');
    TestBed.tick(); // runs the effect that applies the theme
    expect(document.documentElement.getAttribute('data-bs-theme')).toBe('dark');
  });

  it('applies the theme of a loaded user without saving it again', () => {
    const service = TestBed.inject(ThemeService);
    service.useTheme('light');

    TestBed.inject(HttpTestingController).expectNone('/api/auth/me/theme');
    expect(service.theme()).toBe('light');
  });
});
