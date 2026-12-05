import { Component, computed, inject, input, model, signal } from '@angular/core';
import { TranslatePipe } from '@ngx-translate/core';
import { CataloguesService } from '../../../core/services/catalogues.service';
import { PaginationComponent } from '../../../shared/components/pagination/pagination.component';
import { Zone } from '../../../shared/models/pdns.model';
import { ServerPage } from '../../../shared/utils/server-page';
import { SortHeaderComponent } from '../../../shared/components/sort-header/sort-header.component';
import { TableSearchComponent } from '../../../shared/components/table-search/table-search.component';
import { TableSort } from '../../../shared/utils/table-sort';

/** Consumer tab: the consumer catalog zones and the zones each one received (read only). */
@Component({
  selector: 'app-catalog-consumers',
  imports: [TranslatePipe, PaginationComponent, SortHeaderComponent, TableSearchComponent],
  templateUrl: './catalog-consumers.component.html',
  styleUrl: './catalog-consumers.component.css',
})
export class CatalogConsumersComponent {
  private readonly catalogsApi = inject(CataloguesService);

  /** The consumers, loaded by the page: it shows their count in the tab. */
  readonly consumersPage = input.required<ServerPage<Zone>>();
  readonly consumerError = model<string | null>(null);

  readonly consumers = computed(() => this.consumersPage().items());
  readonly isLoadingConsumers = computed(() => this.consumersPage().isLoading());

  readonly selectedConsumer = signal<Zone | null>(null);
  readonly consumerMembersError = signal<string | null>(null);
  readonly consumerMembersSort = new TableSort('consumer-members', ['name', 'kind', 'masters'], {
    column: 'name',
    direction: 'asc',
  });
  readonly consumerMembersPage = new ServerPage<Zone, string>(
    (query, id) => this.catalogsApi.getConsumerMembersPage(id, query),
    {
      source: () => this.selectedConsumer()?.id ?? null,
      sort: this.consumerMembersSort,
      onError: () => this.consumerMembersError.set('Impossible to load consumer members.'),
    }
  );
  readonly consumerMembers = this.consumerMembersPage.items;
  readonly isLoadingConsumerMembers = this.consumerMembersPage.isLoading;

  async loadConsumers(): Promise<void> {
    this.consumerError.set(null);
    await this.consumersPage().reload();
  }

  selectConsumer(consumer: Zone): void {
    // The members page follows the selection.
    this.consumerMembersError.set(null);
    this.selectedConsumer.set(consumer);
  }

  async deleteConsumer(consumer: Zone): Promise<void> {
    if (!confirm(`Delete the consumer "${consumer.name}" ? This action is irreversible.`)) return;
    try {
      await this.catalogsApi.deleteConsumer(consumer.id);
      if (this.selectedConsumer()?.id === consumer.id) this.selectedConsumer.set(null);
      await this.consumersPage().reload();
    } catch {
      this.consumerError.set(`Impossible to delete the consumer "${consumer.name}".`);
    }
  }
}
