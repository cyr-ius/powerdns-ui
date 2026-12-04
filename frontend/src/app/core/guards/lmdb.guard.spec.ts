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
import { ServerService } from '../services/server.service';
import { lmdbGuard } from './lmdb.guard';

describe('lmdbGuard', () => {
  const run = (lmdb: boolean): boolean | UrlTree => {
    TestBed.configureTestingModule({
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    });
    vi.spyOn(TestBed.inject(ServerService), 'supportsViewsAndNetworks').mockReturnValue(lmdb);
    return TestBed.runInInjectionContext(
      () => lmdbGuard({} as ActivatedRouteSnapshot, {} as RouterStateSnapshot) as boolean | UrlTree
    );
  };

  it('hides views and networks when PowerDNS does not run the LMDB backend', () => {
    const result = run(false);
    expect(TestBed.inject(Router).serializeUrl(result as UrlTree)).toBe('/zones');
  });

  it('opens them with the LMDB backend', () => {
    expect(run(true)).toBe(true);
  });
});
