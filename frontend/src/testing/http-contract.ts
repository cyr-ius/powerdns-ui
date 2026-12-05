import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Type } from '@angular/core';
import { TestBed } from '@angular/core/testing';

/** One call of a service and the request it must send to the API. */
export interface HttpCall<T> {
  name: string;
  call: (service: T) => Promise<unknown>;
  method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  url: string;
  /** Expected body; left out, the body is not checked. */
  body?: unknown;
  params?: Record<string, string>;
}

/** Check that each call of the service sends the request the API expects. */
export function describeHttpContract<T>(token: Type<T>, calls: HttpCall<T>[]): void {
  let service: T;
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(token);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  it.each(calls)('$name sends $method $url', async expected => {
    const pending = expected.call(service);
    const request = backend.expectOne(
      req => req.method === expected.method && req.url === expected.url
    );
    if ('body' in expected) expect(request.request.body).toEqual(expected.body);
    for (const [key, value] of Object.entries(expected.params ?? {})) {
      expect(request.request.params.get(key)).toBe(value);
    }
    request.flush(null);
    await pending;
  });
}
