import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { AuthService } from '../services/auth.service';
import { authInterceptor } from './auth.interceptor';

describe('authInterceptor', () => {
  let http: HttpClient;
  let backend: HttpTestingController;
  let auth: AuthService;

  beforeEach(() => {
    // jsdom does not implement matchMedia, read by ThemeService (injected by AuthService).
    Object.defineProperty(window, 'matchMedia', {
      configurable: true,
      writable: true,
      value: () => ({ matches: false, addEventListener: () => undefined }),
    });
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    http = TestBed.inject(HttpClient);
    backend = TestBed.inject(HttpTestingController);
    auth = TestBed.inject(AuthService);
  });

  afterEach(() => backend.verify());

  it('sends the session cookie to the API only', () => {
    void firstValueFrom(http.get('/api/zones'));
    void firstValueFrom(http.get('https://example.test/data'));

    expect(backend.expectOne('/api/zones').request.withCredentials).toBe(true);
    expect(backend.expectOne('https://example.test/data').request.withCredentials).toBe(false);
  });

  it('reports an expired session on a 401 from the API', async () => {
    const call = firstValueFrom(http.get('/api/zones'));
    backend.expectOne('/api/zones').flush(null, { status: 401, statusText: 'Unauthorized' });

    await expect(call).rejects.toMatchObject({ status: 401 });
    expect(auth.sessionExpired()).toBe(true);
  });

  it('does not report an expired session when simply not logged in', async () => {
    const call = firstValueFrom(http.get('/api/auth/me'));
    backend.expectOne('/api/auth/me').flush(null, { status: 401, statusText: 'Unauthorized' });

    await expect(call).rejects.toMatchObject({ status: 401 });
    expect(auth.sessionExpired()).toBe(false);
  });
});
