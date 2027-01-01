import { Component, computed, inject, linkedSignal, OnInit, signal } from '@angular/core';
import { PdnsService } from '../../core/services/pdns.service';
import { AuthService } from '../../core/services/auth.service';
import { CataloguesService } from '../../core/services/catalogues.service';
import { Zone } from '../../shared/models/pdns.model';
import { PaginationComponent } from '../../shared/components/pagination/pagination.component';
import { DEFAULT_PAGE_SIZE, ServerPage } from '../../shared/utils/server-page';
import { TranslatePipe } from '@ngx-translate/core';

type CatalogTab = 'producer' | 'consumer';

import { CatalogConsumersComponent } from './catalog-consumers/catalog-consumers.component';
import { CatalogCreateModalComponent } from './catalog-create-modal/catalog-create-modal.component';
import { SortHeaderComponent } from '../../shared/components/sort-header/sort-header.component';
import { TableSearchComponent } from '../../shared/components/table-search/table-search.component';
import { TableSort, matchesSearch } from '../../shared/utils/table-sort';

/** Catalog zones page: the producers and their members, and the consumers. */
@Component({
  selector: 'app-catalogues',
  imports: [
    TranslatePipe,
    PaginationComponent,
    CatalogConsumersComponent,
    CatalogCreateModalComponent,
    SortHeaderComponent,
    TableSearchComponent,
  ],
  templateUrl: './catalogues.component.html',
  styleUrl: './catalogues.component.css',
})
export class CataloguesComponent implements OnInit {
  private readonly pdns = inject(PdnsService);
  private readonly catalogsApi = inject(CataloguesService);

  /** Only a super admin creates a consumer: its primary creates zones of any name. */
  readonly canCreateConsumer = inject(AuthService).isAdmin;

  readonly activeTab = signal<CatalogTab>('producer');

  // ── Producer ──────────────────────────────────────────────────────────────
  readonly error = signal<string | null>(null);
  readonly cataloguesPage = new ServerPage<Zone>(
    query => this.catalogsApi.getCataloguesPage(query),
    {
      onError: () => this.error.set('Impossible to load catalogues.'),
    }
  );
  readonly catalogues = this.cataloguesPage.items;
  readonly isLoading = this.cataloguesPage.isLoading;

  readonly selectedCatalogue = signal<Zone | null>(null);
  readonly membersError = signal<string | null>(null);
  readonly membersSort = new TableSort('catalog-members', ['name', 'kind'], {
    column: 'name',
    direction: 'asc',
  });
  readonly membersPage = new ServerPage<Zone, string>(
    (query, id) => this.catalogsApi.getCatalogueMembersPage(id, query),
    {
      source: () => this.selectedCatalogue()?.id ?? null,
      sort: this.membersSort,
      onError: () => this.membersError.set('Impossible to load members.'),
    }
  );
  readonly members = this.membersPage.items;
  /** Every zone, to offer those that are not in the selected catalog yet. */
  readonly availableZones = signal<Zone[]>([]);
  private readonly isLoadingZones = signal(false);
  readonly isLoadingMembers = computed(() => this.membersPage.isLoading() || this.isLoadingZones());

  readonly accounts = signal<string[]>([]);

  /** The zones that may join the selected catalog: their catalog field says where they are,
   *  so the members need not be all loaded. */
  readonly nonMembersSort = new TableSort('catalog-non-members', ['name', 'kind'], {
    column: 'name',
    direction: 'asc',
  });
  readonly nonMembersSearch = signal('');
  readonly nonMembers = computed(() => {
    const catalog = this.selectedCatalogue()?.name;
    const search = this.nonMembersSearch();
    const zones = this.availableZones().filter(
      z =>
        z.catalog !== catalog &&
        z.kind !== 'Producer' &&
        z.kind !== 'Consumer' &&
        matchesSearch(search, [z.name, z.kind])
    );
    return this.nonMembersSort.sortRows(zones, { name: z => z.name, kind: z => z.kind });
  });
  readonly nonMembersPageSize = DEFAULT_PAGE_SIZE;
  /** Page of the zones to add, paged in the browser; back to 0 for another catalog,
   *  search or sort. */
  readonly nonMembersPage = linkedSignal({
    source: () => [
      this.selectedCatalogue()?.id,
      this.nonMembersSearch(),
      this.nonMembersSort.column(),
      this.nonMembersSort.direction(),
    ],
    computation: () => 0,
  });
  readonly visibleNonMembers = computed(() => {
    const start = this.nonMembersPage() * this.nonMembersPageSize;
    return this.nonMembers().slice(start, start + this.nonMembersPageSize);
  });

  // ── Consumer ──────────────────────────────────────────────────────────────
  readonly consumerError = signal<string | null>(null);
  readonly consumersPage = new ServerPage<Zone>(query => this.catalogsApi.getConsumersPage(query), {
    onError: () => this.consumerError.set('Impossible to load consumer catalog zones.'),
  });

  async ngOnInit(): Promise<void> {
    await this.loadAccounts();
  }

  // ── Producer methods ──────────────────────────────────────────────────────

  async loadCatalogues(): Promise<void> {
    this.error.set(null);
    await this.cataloguesPage.reload();
  }

  async loadAccounts(): Promise<void> {
    try {
      this.accounts.set(await this.pdns.getAccounts());
    } catch {
      // non-blocking
    }
  }

  async selectCatalogue(cat: Zone): Promise<void> {
    // The members page follows the selection; only the zones to add are loaded here.
    this.selectedCatalogue.set(cat);
    this.membersError.set(null);
    this.isLoadingZones.set(true);
    try {
      this.availableZones.set(await this.pdns.getZones());
    } catch {
      this.membersError.set('Impossible to load members.');
    } finally {
      this.isLoadingZones.set(false);
    }
  }

  /** Record in the loaded zones that a zone joined or left a catalog. */
  private setZoneCatalog(zoneId: string, catalog: string | null): void {
    this.availableZones.update(list => list.map(z => (z.id === zoneId ? { ...z, catalog } : z)));
  }

  async addMember(zone: Zone): Promise<void> {
    const cat = this.selectedCatalogue();
    if (!cat) return;
    try {
      await this.catalogsApi.addCatalogueMember(cat.id, zone.id);
      this.setZoneCatalog(zone.id, cat.name);
      await this.membersPage.reload();
    } catch {
      this.membersError.set(`Impossible to add "${zone.name}" to the catalogue.`);
    }
  }

  async removeMember(zone: Zone): Promise<void> {
    const cat = this.selectedCatalogue();
    if (!cat) return;
    if (!confirm(`Remove "${zone.name}" from the catalogue "${cat.name}" ?`)) return;
    try {
      await this.catalogsApi.removeCatalogueMember(cat.id, zone.id);
      this.setZoneCatalog(zone.id, null);
      await this.membersPage.reload();
    } catch {
      this.membersError.set(`Impossible to remove "${zone.name}" from the catalogue.`);
    }
  }

  async deleteCatalogue(cat: Zone): Promise<void> {
    if (!confirm(`Delete the catalogue "${cat.name}" ? This action is irreversible.`)) return;
    try {
      await this.catalogsApi.deleteCatalogue(cat.id);
      if (this.selectedCatalogue()?.id === cat.id) this.selectedCatalogue.set(null);
      await this.cataloguesPage.reload();
    } catch {
      this.error.set(`Impossible to delete the catalogue "${cat.name}".`);
    }
  }

  // ── Creation ──────────────────────────────────────────────────────────────

  /** The kind of catalog being created, when the creation modal is open. */
  readonly createKind = signal<'Producer' | 'Consumer' | null>(null);

  async onCreated(kind: 'Producer' | 'Consumer'): Promise<void> {
    this.createKind.set(null);
    if (kind === 'Consumer') {
      this.consumerError.set(null);
      await this.consumersPage.reload();
    } else {
      await this.loadCatalogues();
    }
  }
}
