import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { provideTranslateService } from '@ngx-translate/core';
import { PdnsService } from '../../../core/services/pdns.service';
import { CataloguesService } from '../../../core/services/catalogues.service';
import { PageQuery, Zone } from '../../../shared/models/pdns.model';
import { ZoneListComponent } from './zone-list.component';

const ZONES: Zone[] = Array.from({ length: 120 }, (_, i) => ({
  id: `z${String(i).padStart(3, '0')}.test.`,
  name: `z${String(i).padStart(3, '0')}.test.`,
  kind: 'Native',
  serial: 1,
  dnssec: false,
  account: null,
  catalog: null,
  masters: [],
}));

function setup() {
  const queries: PageQuery[] = [];
  const pdns = {
    getZonesPage: async (query: PageQuery) => {
      queries.push(query);
      const matching = ZONES.filter(z => z.name.includes(query.q ?? ''));
      return {
        items: matching.slice(query.offset, query.offset + query.limit),
        total: matching.length,
      };
    },
    getAccounts: async () => [],
  };
  TestBed.configureTestingModule({
    imports: [ZoneListComponent],
    providers: [
      provideRouter([]),
      provideTranslateService({ lang: 'en' }),
      { provide: PdnsService, useValue: pdns },
      { provide: CataloguesService, useValue: { getCatalogues: async () => [] } },
    ],
  });
  const fixture = TestBed.createComponent(ZoneListComponent);
  return { fixture, component: fixture.componentInstance, queries };
}

/** Let the 250 ms debounce elapse and the page load. */
async function settle(): Promise<void> {
  await vi.advanceTimersByTimeAsync(300);
}

describe('ZoneListComponent', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('loads the first page from the server', async () => {
    const { fixture, component, queries } = setup();
    fixture.detectChanges();
    await settle();

    expect(queries).toEqual([{ offset: 0, limit: 50, q: undefined, sort: 'name', order: 'asc' }]);
    expect(component.zones()).toHaveLength(50);
    expect(component.total()).toBe(120);
  });

  it('asks the next page with an offset', async () => {
    const { fixture, component, queries } = setup();
    fixture.detectChanges();
    await settle();

    component.page.set(2);
    fixture.detectChanges();
    await settle();

    expect(queries.at(-1)).toEqual({
      offset: 100,
      limit: 50,
      q: undefined,
      sort: 'name',
      order: 'asc',
    });
    expect(component.zones()).toHaveLength(20);
  });

  it('searches on the server and goes back to the first page', async () => {
    const { fixture, component, queries } = setup();
    fixture.detectChanges();
    await settle();
    component.page.set(1);
    fixture.detectChanges();
    await settle();

    component.searchModel.set({ search: 'z11' });
    fixture.detectChanges();
    await settle();

    expect(component.page()).toBe(0);
    expect(queries.at(-1)).toEqual({ offset: 0, limit: 50, q: 'z11', sort: 'name', order: 'asc' });
    expect(component.total()).toBe(10);
  });
});
