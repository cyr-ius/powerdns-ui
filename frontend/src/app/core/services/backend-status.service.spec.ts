import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { BackendStatusService } from './backend-status.service';

describe('BackendStatusService', () => {
  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
  });

  it('reports the backend unavailable when the health probe fails, then back', async () => {
    const status = TestBed.inject(BackendStatusService);
    const backend = TestBed.inject(HttpTestingController);

    const down = status.probe();
    backend.expectOne('/api/health').flush(null, { status: 502, statusText: 'Bad Gateway' });
    expect(await down).toBe(false);
    expect(status.available()).toBe(false);

    const up = status.probe();
    backend.expectOne('/api/health').flush({ status: 'healthy' });
    expect(await up).toBe(true);
    expect(status.available()).toBe(true);
  });
});
