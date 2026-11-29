import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { provideTranslateService, TranslateService } from '@ngx-translate/core';
import { App } from './app';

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
      providers: [provideRouter([]), provideTranslateService({ lang: 'en' })],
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
});
