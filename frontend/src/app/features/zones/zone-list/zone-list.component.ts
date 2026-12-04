import {
  Component,
  computed,
  DestroyRef,
  inject,
  linkedSignal,
  OnInit,
  signal,
} from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { form, FormField, required, submit } from '@angular/forms/signals';
import { RouterLink } from '@angular/router';
import { PdnsService } from '../../../core/services/pdns.service';
import { CataloguesService } from '../../../core/services/catalogues.service';
import { Zone } from '../../../shared/models/pdns.model';
import { cidrToReverseZoneName } from '../../../shared/utils/dns-reverse.utils';
import { ServerPage } from '../../../shared/utils/server-page';
import { TranslatePipe } from '@ngx-translate/core';
import { PaginationComponent } from '../../../shared/components/pagination/pagination.component';
import { ModalDirective } from '../../../shared/directives/modal.directive';
import { SortHeaderComponent } from '../../../shared/components/sort-header/sort-header.component';
import { TableSort } from '../../../shared/utils/table-sort';

@Component({
  selector: 'app-zone-list',
  imports: [
    ModalDirective,
    RouterLink,
    FormField,
    TranslatePipe,
    PaginationComponent,
    SortHeaderComponent,
  ],
  templateUrl: './zone-list.component.html',
  styleUrl: './zone-list.component.css',
})
export class ZoneListComponent implements OnInit {
  private readonly pdns = inject(PdnsService);
  private readonly catalogsApi = inject(CataloguesService);

  readonly sort = new TableSort('zones', ['name', 'kind', 'serial', 'dnssec'], {
    column: 'name',
    direction: 'asc',
  });
  readonly zonesPage = new ServerPage<Zone>(query => this.pdns.getZonesPage(query), {
    search: () => this.searchModel().search,
    sort: this.sort,
    onError: () => this.error.set('Unable to load DNS zones.'),
  });
  readonly pageSize = this.zonesPage.pageSize;
  /** The zones of the current page. */
  readonly zones = this.zonesPage.items;
  /** Number of zones matching the search, all pages included. */
  readonly total = this.zonesPage.total;
  /** Current page, counted from 0. */
  readonly page = this.zonesPage.page;
  readonly isLoading = this.zonesPage.isLoading;
  readonly error = signal<string | null>(null);
  readonly showCreateModal = signal(false);
  readonly createError = signal<string | null>(null);
  readonly isCreating = signal(false);

  readonly searchModel = signal({ search: '' });
  readonly searchForm = form(this.searchModel);

  readonly accounts = signal<string[]>([]);
  readonly catalogues = signal<Zone[]>([]);

  readonly createMode = signal<'standard' | 'reverse'>('standard');
  readonly reverseCidr = signal('');
  readonly reverseZoneName = computed(() => cidrToReverseZoneName(this.reverseCidr()));

  readonly createModel = signal({
    name: '',
    kind: 'Native',
    nameservers: '',
    account: '',
    catalog: '',
    soaEditApi: '',
  });
  readonly createForm = form(this.createModel, s => {
    required(s.name, { message: 'The zone name is required' });
    required(s.nameservers, {
      message: 'At least one nameserver is required (defines the SOA mname)',
    });
  });

  async ngOnInit(): Promise<void> {
    await Promise.all([this.loadAccounts(), this.loadCatalogues()]);
  }

  async loadAccounts(): Promise<void> {
    try {
      this.accounts.set(await this.pdns.getAccounts());
    } catch {
      // non-blocking
    }
  }

  async loadCatalogues(): Promise<void> {
    try {
      this.catalogues.set(await this.catalogsApi.getCatalogues());
    } catch {
      // non-blocking
    }
  }

  async loadZones(): Promise<void> {
    this.error.set(null);
    await this.zonesPage.reload();
  }

  openCreateModal(): void {
    this.createModel.set({
      name: '',
      kind: 'Native',
      nameservers: '',
      account: '',
      catalog: '',
      soaEditApi: '',
    });
    this.createError.set(null);
    this.createMode.set('standard');
    this.reverseCidr.set('');
    this.showCreateModal.set(true);
  }

  closeCreateModal(): void {
    this.showCreateModal.set(false);
  }

  onCreate(): void {
    if (this.createMode() === 'reverse') {
      const genName = this.reverseZoneName();
      if (!genName) {
        this.createError.set('Invalid CIDR network. Examples: 192.168.1.0/24 or 2001:db8::/32');
        return;
      }
      this.createModel.update(m => ({ ...m, name: genName }));
    }

    submit(this.createForm, async () => {
      this.isCreating.set(true);
      this.createError.set(null);
      try {
        const { name, kind, nameservers, account, catalog, soaEditApi } = this.createModel();
        const nsList = nameservers
          .split(',')
          .map(s => s.trim())
          .filter(s => s.length > 0);
        await this.pdns.createZone({
          name,
          kind,
          nameservers: nsList,
          masters: [],
          account: account || undefined,
          catalog: catalog || undefined,
          soa_edit_api: soaEditApi || undefined,
        });
        this.showCreateModal.set(false);
        await this.loadZones();
      } catch {
        this.createError.set('Error occurred while creating the zone.');
      } finally {
        this.isCreating.set(false);
      }
    });
  }

  async deleteZone(zone: Zone): Promise<void> {
    if (!confirm(`Delete the zone "${zone.name}" ? This action is irreversible.`)) return;
    try {
      await this.pdns.deleteZone(zone.id);
      await this.loadZones();
    } catch {
      this.error.set(`Error occurred while deleting the zone "${zone.name}".`);
    }
  }

  trackById(_: number, zone: Zone): string {
    return zone.id;
  }
}
