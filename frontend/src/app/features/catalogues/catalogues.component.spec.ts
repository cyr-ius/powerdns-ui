import { TestBed } from '@angular/core/testing';
import { provideTranslateService } from '@ngx-translate/core';
import { PdnsService } from '../../core/services/pdns.service';
import { CataloguesService } from '../../core/services/catalogues.service';
import { Zone } from '../../shared/models/pdns.model';
import { CataloguesComponent } from './catalogues.component';

function zone(name: string, kind = 'Native', catalog: string | null = null): Zone {
  return { id: name, name, kind, serial: 1, dnssec: false, account: null, catalog, masters: [] };
}

const CATALOG = zone('catalog.test.', 'Producer');
const ZONES = [
  CATALOG,
  zone('member.test.', 'Native', 'catalog.test.'),
  zone('free.test.'),
  zone('elsewhere.test.', 'Native', 'other-catalog.test.'),
  zone('consumer.test.', 'Consumer'),
];

function setup() {
  const added: string[] = [];
  const pdns = {
    getAccounts: async () => [],
    getZones: async () => ZONES,
  };
  const catalogs = {
    getCataloguesPage: async () => ({ items: [CATALOG], total: 1 }),
    getConsumersPage: async () => ({ items: [], total: 0 }),
    getCatalogueMembersPage: async () => ({ items: [ZONES[1]], total: 1 }),
    addCatalogueMember: async (_: string, id: string) => void added.push(id),
    removeCatalogueMember: async () => undefined,
  };
  TestBed.configureTestingModule({
    imports: [CataloguesComponent],
    providers: [
      provideTranslateService({ lang: 'en' }),
      { provide: PdnsService, useValue: pdns },
      { provide: CataloguesService, useValue: catalogs },
    ],
  });
  const component = TestBed.createComponent(CataloguesComponent).componentInstance;
  return { component, added };
}

const names = (zones: Zone[]) => zones.map(z => z.name);

describe('CataloguesComponent', () => {
  it('offers the zones outside the catalog, without the catalog zones', async () => {
    const { component } = setup();
    await component.selectCatalogue(CATALOG);

    expect(names(component.nonMembers())).toEqual(['free.test.', 'elsewhere.test.']);
  });

  it('moves a zone between the offered zones and the members', async () => {
    const { component, added } = setup();
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    await component.selectCatalogue(CATALOG);

    await component.addMember(ZONES[2]);
    expect(added).toEqual(['free.test.']);
    expect(names(component.nonMembers())).toEqual(['elsewhere.test.']);

    await component.removeMember(ZONES[1]);
    expect(names(component.nonMembers())).toEqual(['member.test.', 'elsewhere.test.']);
  });
});
