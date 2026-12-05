import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ServerService } from './server.service';

describe('ServerService', () => {
  let service: ServerService;
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(ServerService);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  const init = async (launch: string): Promise<void> => {
    const pending = service.init();
    backend.expectOne('/api/config').flush([{ name: 'launch', value: launch }]);
    await pending;
  };

  it.each([
    ['lmdb', true],
    ['gmysql, lmdb:primary', true],
    ['gmysql', false],
  ])('offers views and networks with the backends "%s": %s', async (launch, expected) => {
    await init(launch);
    expect(service.supportsViewsAndNetworks()).toBe(expected);
  });

  it('hides views and networks when the configuration cannot be read', async () => {
    const pending = service.init();
    backend
      .expectOne('/api/config')
      .flush({ detail: 'Forbidden' }, { status: 403, statusText: 'Forbidden' });
    await pending;
    expect(service.supportsViewsAndNetworks()).toBe(false);
  });
});
