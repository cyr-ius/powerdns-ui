import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { AppInfo, AppInfoService } from './app-info.service';

const INFO = { version: '1.2.0', update_check_enabled: true } as AppInfo;

describe('AppInfoService', () => {
  let service: AppInfoService;
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(AppInfoService);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  const load = async (info: AppInfo, latest: string | null): Promise<void> => {
    const loading = service.load();
    backend.expectOne('/api/info').flush(info);
    await Promise.resolve();
    if (info.update_check_enabled) {
      backend.expectOne('/api/update-check').flush({
        enabled: true,
        latest_version: latest,
        url: latest ? `https://github.com/cyr-ius/powerdns-ui/releases/tag/v${latest}` : null,
      });
    }
    await loading;
  };

  it('announces a newer release relayed by the backend', async () => {
    await load(INFO, '1.3.0');
    expect(service.updateAvailable()).toBe(true);
  });

  it('announces nothing when the running version is the latest', async () => {
    await load(INFO, '1.2.0');
    expect(service.updateAvailable()).toBe(false);
  });

  it('never asks for the latest release when the check is disabled', async () => {
    await load({ ...INFO, update_check_enabled: false }, null);
    expect(service.updateAvailable()).toBe(false);
    expect(service.releaseCheckDone()).toBe(true);
  });
});
