import { HttpClient, provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { getPage } from './http-page';

describe('getPage', () => {
  let http: HttpClient;
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    http = TestBed.inject(HttpClient);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  it('sends the page query and reads the total from X-Total-Count', async () => {
    const page = getPage<string>(http, '/api/views', {
      offset: 50,
      limit: 25,
      q: 'int',
      sort: 'name',
      order: 'desc',
    });
    const request = backend.expectOne(req => req.url === '/api/views');
    expect(request.request.params.toString()).toBe('offset=50&limit=25&q=int&sort=name&order=desc');
    request.flush(['internal'], { headers: { 'X-Total-Count': '51' } });
    expect(await page).toEqual({ items: ['internal'], total: 51 });
  });

  it('leaves out the empty options and counts the items without the header', async () => {
    const page = getPage<string>(http, '/api/views', { offset: 0, limit: 25 });
    const request = backend.expectOne(req => req.url === '/api/views');
    expect(request.request.params.toString()).toBe('offset=0&limit=25');
    request.flush(['a', 'b']);
    expect(await page).toEqual({ items: ['a', 'b'], total: 2 });
  });
});
