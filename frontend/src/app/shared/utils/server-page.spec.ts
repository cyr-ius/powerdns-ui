import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { Page, PageQuery } from '../models/pdns.model';
import { ServerPage } from './server-page';
import { TableSort } from './table-sort';

/** Let the page-change emission (timer 0) and the fetch settle. */
const settle = () => new Promise(resolve => setTimeout(resolve, 20));
/** Let the 250 ms search debounce elapse. */
const settleSearch = () => new Promise(resolve => setTimeout(resolve, 320));

function list(size: number, key = 'item'): string[] {
  return Array.from({ length: size }, (_, i) => `${key}-${String(i).padStart(3, '0')}`);
}

function fakeServer(items: () => string[]) {
  const calls: { query: PageQuery; key: unknown }[] = [];
  const fetch = async (query: PageQuery, key: unknown): Promise<Page<string>> => {
    calls.push({ query, key });
    const matching = items().filter(i => i.includes(query.q ?? ''));
    return {
      items: matching.slice(query.offset, query.offset + query.limit),
      total: matching.length,
    };
  };
  return { calls, fetch };
}

describe('ServerPage', () => {
  it('loads the first page, then the page asked', async () => {
    const server = fakeServer(() => list(120));
    const page = TestBed.runInInjectionContext(() => new ServerPage<string>(server.fetch));
    TestBed.tick();
    await settle();
    expect(page.items()).toHaveLength(50);
    expect(page.total()).toBe(120);

    page.page.set(2);
    TestBed.tick();
    await settle();
    expect(server.calls.at(-1)!.query).toEqual({ offset: 100, limit: 50, q: undefined });
    expect(page.items()).toHaveLength(20);
  });

  it('loads nothing without a source, and starts over for a new source', async () => {
    const source = signal<string | null>(null);
    const server = fakeServer(() => list(120, source() ?? ''));
    const page = TestBed.runInInjectionContext(
      () => new ServerPage<string, string>(server.fetch, { source: () => source() })
    );
    TestBed.tick();
    await settle();
    expect(server.calls).toHaveLength(0);
    expect(page.items()).toEqual([]);

    source.set('a');
    TestBed.tick();
    await settle();
    page.page.set(1);
    TestBed.tick();
    await settle();
    expect(server.calls.at(-1)).toEqual({
      query: { offset: 50, limit: 50, q: undefined },
      key: 'a',
    });

    source.set('b');
    TestBed.tick();
    await settle();
    expect(page.page()).toBe(0);
    expect(server.calls.at(-1)).toEqual({
      query: { offset: 0, limit: 50, q: undefined },
      key: 'b',
    });
  });

  it('searches once the typing stops, from the first page', async () => {
    const server = fakeServer(() => list(120));
    const page = TestBed.runInInjectionContext(() => new ServerPage<string>(server.fetch));
    TestBed.tick();
    await settle();
    page.page.set(1);
    TestBed.tick();
    await settle();

    page.search.set('item-01');
    TestBed.tick();
    await settleSearch();
    expect(page.page()).toBe(0);
    expect(server.calls.at(-1)!.query).toEqual({ offset: 0, limit: 50, q: 'item-01' });
    expect(page.total()).toBe(10);
  });

  it('shows the page before when the last item of the last page is removed', async () => {
    const items = signal(list(51));
    const server = fakeServer(() => items());
    const page = TestBed.runInInjectionContext(() => new ServerPage<string>(server.fetch));
    TestBed.tick();
    await settle();
    page.page.set(1);
    TestBed.tick();
    await settle();
    expect(page.items()).toEqual(['item-050']);

    items.set(list(50));
    await page.reload();
    TestBed.tick();
    await settle();
    expect(page.page()).toBe(0);
    expect(page.items()).toHaveLength(50);
  });

  it('ignores an answer that comes after a newer request', async () => {
    let release: (() => void) | undefined;
    const fetch = async (query: PageQuery): Promise<Page<string>> => {
      if (query.offset === 0 && !release) {
        await new Promise<void>(resolve => (release = resolve));
        return { items: ['stale'], total: 1 };
      }
      return { items: ['fresh'], total: 1 };
    };
    const page = TestBed.runInInjectionContext(() => new ServerPage<string>(fetch));
    TestBed.tick();
    await settle();
    const newer = page.reload();
    await newer;
    release!();
    await settle();
    expect(page.items()).toEqual(['fresh']);
  });

  it('asks the server for the sorted column, and starts over from the first page', async () => {
    localStorage.clear();
    const server = fakeServer(() => list(120));
    const sort = new TableSort('server-page-spec', ['name', 'kind'], {
      column: 'name',
      direction: 'asc',
    });
    const page = TestBed.runInInjectionContext(
      () => new ServerPage<string>(server.fetch, { sort })
    );
    TestBed.tick();
    await settle();
    page.page.set(1);
    TestBed.tick();
    await settle();

    sort.toggle('kind');
    TestBed.tick();
    await settle();
    expect(page.page()).toBe(0);
    expect(server.calls.at(-1)!.query).toEqual({
      offset: 0,
      limit: 50,
      sort: 'kind',
      order: 'asc',
    });
  });
});
