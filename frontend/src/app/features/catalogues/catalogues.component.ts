import { Component, computed, inject, linkedSignal, OnInit, signal } from '@angular/core';
import { form, FormField, required, submit } from '@angular/forms/signals';
import { PdnsService } from '../../core/services/pdns.service';
import { Zone } from '../../shared/models/pdns.model';
import { PaginationComponent } from '../../shared/components/pagination/pagination.component';
import { DEFAULT_PAGE_SIZE, ServerPage } from '../../shared/utils/server-page';
import { TranslatePipe } from '@ngx-translate/core';

type CatalogTab = 'producer' | 'consumer';

import { ModalDirective } from '../../shared/directives/modal.directive';
@Component({
  selector: 'app-catalogues',
  imports: [ModalDirective, FormField, TranslatePipe, PaginationComponent],
  templateUrl: './catalogues.component.html',
  styleUrl: './catalogues.component.css',
})
export class CataloguesComponent implements OnInit {
  private readonly pdns = inject(PdnsService);

  readonly activeTab = signal<CatalogTab>('producer');

  // ── Producer ──────────────────────────────────────────────────────────────
  readonly error = signal<string | null>(null);
  readonly cataloguesPage = new ServerPage<Zone>(query => this.pdns.getCataloguesPage(query), {
    onError: () => this.error.set('Impossible to load catalogues.'),
  });
  readonly catalogues = this.cataloguesPage.items;
  readonly isLoading = this.cataloguesPage.isLoading;

  readonly selectedCatalogue = signal<Zone | null>(null);
  readonly membersError = signal<string | null>(null);
  readonly membersPage = new ServerPage<Zone, string>(
    (query, id) => this.pdns.getCatalogueMembersPage(id, query),
    {
      source: () => this.selectedCatalogue()?.id ?? null,
      onError: () => this.membersError.set('Impossible to load members.'),
    }
  );
  readonly members = this.membersPage.items;
  /** Every zone, to offer those that are not in the selected catalog yet. */
  readonly availableZones = signal<Zone[]>([]);
  private readonly isLoadingZones = signal(false);
  readonly isLoadingMembers = computed(() => this.membersPage.isLoading() || this.isLoadingZones());

  readonly showCreateModal = signal(false);
  readonly createError = signal<string | null>(null);
  readonly isCreating = signal(false);

  readonly createModel = signal({ name: '', nameservers: '', account: '' });
  readonly createForm = form(this.createModel, s => {
    required(s.name, { message: 'The catalogue name is required' });
  });

  readonly accounts = signal<string[]>([]);

  /** The zones that may join the selected catalog: their catalog field says where they are,
   *  so the members need not be all loaded. */
  readonly nonMembers = computed(() => {
    const catalog = this.selectedCatalogue()?.name;
    return this.availableZones().filter(
      z => z.catalog !== catalog && z.kind !== 'Producer' && z.kind !== 'Consumer'
    );
  });
  readonly nonMembersPageSize = DEFAULT_PAGE_SIZE;
  /** Page of the zones to add, paged in the browser; back to 0 for another catalog. */
  readonly nonMembersPage = linkedSignal({
    source: () => this.selectedCatalogue()?.id,
    computation: () => 0,
  });
  readonly visibleNonMembers = computed(() => {
    const start = this.nonMembersPage() * this.nonMembersPageSize;
    return this.nonMembers().slice(start, start + this.nonMembersPageSize);
  });

  // ── Consumer ──────────────────────────────────────────────────────────────
  readonly consumerError = signal<string | null>(null);
  readonly consumersPage = new ServerPage<Zone>(query => this.pdns.getConsumersPage(query), {
    onError: () => this.consumerError.set('Impossible to load consumer catalog zones.'),
  });
  readonly consumers = this.consumersPage.items;
  readonly isLoadingConsumers = this.consumersPage.isLoading;

  readonly selectedConsumer = signal<Zone | null>(null);
  readonly consumerMembersError = signal<string | null>(null);
  readonly consumerMembersPage = new ServerPage<Zone, string>(
    (query, id) => this.pdns.getConsumerMembersPage(id, query),
    {
      source: () => this.selectedConsumer()?.id ?? null,
      onError: () => this.consumerMembersError.set('Impossible to load consumer members.'),
    }
  );
  readonly consumerMembers = this.consumerMembersPage.items;
  readonly isLoadingConsumerMembers = this.consumerMembersPage.isLoading;

  readonly showCreateConsumerModal = signal(false);
  readonly createConsumerError = signal<string | null>(null);
  readonly isCreatingConsumer = signal(false);

  readonly createConsumerModel = signal({ name: '', masters: '', account: '' });
  readonly createConsumerForm = form(this.createConsumerModel, s => {
    required(s.name, { message: 'The consumer name is required' });
    required(s.masters, { message: 'At least one master server is required' });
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
      await this.pdns.addCatalogueMember(cat.id, zone.id);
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
      await this.pdns.removeCatalogueMember(cat.id, zone.id);
      this.setZoneCatalog(zone.id, null);
      await this.membersPage.reload();
    } catch {
      this.membersError.set(`Impossible to remove "${zone.name}" from the catalogue.`);
    }
  }

  openCreateModal(): void {
    this.createModel.set({ name: '', nameservers: '', account: '' });
    this.createError.set(null);
    this.showCreateModal.set(true);
  }

  closeCreateModal(): void {
    this.showCreateModal.set(false);
  }

  onCreate(): void {
    submit(this.createForm, async () => {
      this.isCreating.set(true);
      this.createError.set(null);
      try {
        const { name, nameservers, account } = this.createModel();
        const nsList = nameservers
          .split(',')
          .map(s => s.trim())
          .filter(s => s.length > 0);
        await this.pdns.createCatalogue({
          name,
          kind: 'Producer',
          nameservers: nsList,
          masters: [],
          account: account || undefined,
        });
        this.showCreateModal.set(false);
        await this.loadCatalogues();
      } catch {
        this.createError.set('Error occurred while creating the catalogue.');
      } finally {
        this.isCreating.set(false);
      }
    });
  }

  async deleteCatalogue(cat: Zone): Promise<void> {
    if (!confirm(`Delete the catalogue "${cat.name}" ? This action is irreversible.`)) return;
    try {
      await this.pdns.deleteCatalogue(cat.id);
      if (this.selectedCatalogue()?.id === cat.id) this.selectedCatalogue.set(null);
      await this.cataloguesPage.reload();
    } catch {
      this.error.set(`Impossible to delete the catalogue "${cat.name}".`);
    }
  }

  // ── Consumer methods ──────────────────────────────────────────────────────

  async loadConsumers(): Promise<void> {
    this.consumerError.set(null);
    await this.consumersPage.reload();
  }

  selectConsumer(consumer: Zone): void {
    // The members page follows the selection.
    this.consumerMembersError.set(null);
    this.selectedConsumer.set(consumer);
  }

  openCreateConsumerModal(): void {
    this.createConsumerModel.set({ name: '', masters: '', account: '' });
    this.createConsumerError.set(null);
    this.showCreateConsumerModal.set(true);
  }

  closeCreateConsumerModal(): void {
    this.showCreateConsumerModal.set(false);
  }

  onCreateConsumer(): void {
    submit(this.createConsumerForm, async () => {
      this.isCreatingConsumer.set(true);
      this.createConsumerError.set(null);
      try {
        const { name, masters, account } = this.createConsumerModel();
        const mastersList = masters
          .split(',')
          .map(s => s.trim())
          .filter(s => s.length > 0);
        await this.pdns.createConsumer({
          name,
          kind: 'Consumer',
          nameservers: [],
          masters: mastersList,
          account: account || undefined,
        });
        this.showCreateConsumerModal.set(false);
        await this.loadConsumers();
      } catch {
        this.createConsumerError.set('Error occurred while creating the consumer catalog zone.');
      } finally {
        this.isCreatingConsumer.set(false);
      }
    });
  }

  async deleteConsumer(consumer: Zone): Promise<void> {
    if (!confirm(`Delete the consumer "${consumer.name}" ? This action is irreversible.`)) return;
    try {
      await this.pdns.deleteConsumer(consumer.id);
      if (this.selectedConsumer()?.id === consumer.id) this.selectedConsumer.set(null);
      await this.consumersPage.reload();
    } catch {
      this.consumerError.set(`Impossible to delete the consumer "${consumer.name}".`);
    }
  }

  trackById(_: number, zone: Zone): string {
    return zone.id;
  }
}
