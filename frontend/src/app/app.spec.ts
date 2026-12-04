import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { provideTranslateService, TranslateService } from '@ngx-translate/core';
import { App } from './app';
import { BackendStatusService } from './core/services/backend-status.service';

describe('App', () => {
  beforeEach(async () => {
    // jsdom does not implement matchMedia, which ThemeService reads for the "auto" theme.
    Object.defineProperty(window, 'matchMedia', {
      configurable: true,
      writable: true,
      value: (query: string): MediaQueryList =>
        ({
          matches: false,
          media: query,
          onchange: null,
          addEventListener: () => undefined,
          removeEventListener: () => undefined,
          addListener: () => undefined,
          removeListener: () => undefined,
          dispatchEvent: () => false,
        }) as MediaQueryList,
    });
    localStorage.clear();

    await TestBed.configureTestingModule({
      imports: [App],
      providers: [
        provideRouter([]),
        provideTranslateService({ lang: 'en' }),
        provideHttpClient(),
        provideHttpClientTesting(),
      ],
    }).compileComponents();
  });

  it('should create the app', () => {
    const fixture = TestBed.createComponent(App);
    expect(fixture.componentInstance).toBeTruthy();
  });

  it('should use the stored language when it is supported', () => {
    localStorage.setItem('lang', 'fr');
    TestBed.createComponent(App);
    expect(TestBed.inject(TranslateService).getCurrentLang()).toBe('fr');
  });

  it('should fall back to English for an unsupported language', () => {
    localStorage.setItem('lang', 'xx');
    TestBed.createComponent(App);
    expect(TestBed.inject(TranslateService).getCurrentLang()).toBe('en');
  });

  it('shows the unavailable page when the backend does not answer', async () => {
    const backend = TestBed.inject(BackendStatusService);
    const probe = backend.probe();
    TestBed.inject(HttpTestingController)
      .expectOne('/api/health')
      .flush(null, { status: 502, statusText: 'Bad Gateway' });
    expect(await probe).toBe(false);

    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    const page: HTMLElement = fixture.nativeElement;
    expect(page.querySelector('app-backend-unavailable')).not.toBeNull();
    expect(page.querySelector('[data-testid="backend-retry"]')).not.toBeNull();
  });
});
