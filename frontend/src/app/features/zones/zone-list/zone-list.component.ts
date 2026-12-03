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
import { Zone } from '../../../shared/models/pdns.model';
import { cidrToReverseZoneName } from '../../../shared/utils/dns-reverse.utils';
import { TranslatePipe } from '@ngx-translate/core';
import { debounceTime, distinctUntilChanged, map } from 'rxjs';
import { PaginationComponent } from '../../../shared/components/pagination/pagination.component';

@Component({
  selector: 'app-zone-list',
  imports: [RouterLink, FormField, TranslatePipe, PaginationComponent],
  templateUrl: './zone-list.component.html',
  styleUrl: './zone-list.component.css',
})
export class ZoneListComponent implements OnInit {
  private readonly pdns = inject(PdnsService);
  private readonly destroyRef = inject(DestroyRef);

  /** Zones shown per page; the server sorts, filters and slices the list. */
  readonly pageSize = 50;

  /** The zones of the current page. */
  readonly zones = signal<Zone[]>([]);
  /** Number of zones matching the search, all pages included. */
  readonly total = signal(0);
  readonly isLoading = signal(false);
  readonly error = signal<string | null>(null);
  readonly showCreateModal = signal(false);
  readonly createError = signal<string | null>(null);
  readonly isCreating = signal(false);

  readonly searchModel = signal({ search: '' });
  readonly searchForm = form(this.searchModel);

  private readonly searchTerm = computed(() => this.searchModel().search.trim());
  /** Current page, counted from 0; back to the first page when the search changes. */
  readonly page = linkedSignal({ source: this.searchTerm, computation: () => 0 });

  /** Number of the last request sent: a slower, older answer is ignored. */
  private request = 0;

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

  constructor() {
    // Reload on every page change, and once the user stops typing a search.
    toObservable(computed(() => ({ q: this.searchTerm(), page: this.page() })))
      .pipe(
        debounceTime(250),
        map(query => JSON.stringify(query)),
        distinctUntilChanged(),
        takeUntilDestroyed(this.destroyRef)
      )
      .subscribe(() => void this.loadZones());
  }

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
      this.catalogues.set(await this.pdns.getCatalogues());
    } catch {
      // non-blocking
    }
  }

  async loadZones(): Promise<void> {
    this.isLoading.set(true);
    this.error.set(null);
    try {
      const request = ++this.request;
      const result = await this.pdns.getZonesPage({
        offset: this.page() * this.pageSize,
        limit: this.pageSize,
        q: this.searchTerm() || undefined,
      });
      if (request !== this.request) return;
      // The last zone of the last page was deleted: show the page before.
      if (result.items.length === 0 && this.page() > 0) {
        this.page.update(p => p - 1);
        return;
      }
      this.zones.set(result.items);
      this.total.set(result.total);
    } catch {
      this.error.set('Unable to load DNS zones.');
    } finally {
      this.isLoading.set(false);
    }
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
