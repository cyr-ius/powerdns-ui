import { Component, inject, signal } from '@angular/core';
import { form, FormField, required, submit } from '@angular/forms/signals';
import { AutoprimariesService } from '../../core/services/autoprimaries.service';
import { PaginationComponent } from '../../shared/components/pagination/pagination.component';
import { Autoprimary } from '../../shared/models/pdns.model';
import { ServerPage } from '../../shared/utils/server-page';
import { TranslatePipe } from '@ngx-translate/core';
import { ModalDirective } from '../../shared/directives/modal.directive';
import { SortHeaderComponent } from '../../shared/components/sort-header/sort-header.component';
import { TableSearchComponent } from '../../shared/components/table-search/table-search.component';
import { TableSort } from '../../shared/utils/table-sort';

@Component({
  selector: 'app-autoprimaries',
  imports: [
    ModalDirective,
    FormField,
    TranslatePipe,
    PaginationComponent,
    SortHeaderComponent,
    TableSearchComponent,
  ],
  templateUrl: './autoprimaries.component.html',
  styleUrl: './autoprimaries.component.css',
})
export class AutoprimariesComponent {
  private readonly autoprimariesApi = inject(AutoprimariesService);

  readonly error = signal<string | null>(null);
  readonly sort = new TableSort('autoprimaries', ['ip', 'nameserver', 'account'], {
    column: 'nameserver',
    direction: 'asc',
  });
  readonly autoprimariesPage = new ServerPage<Autoprimary>(
    query => this.autoprimariesApi.getAutoprimariesPage(query),
    {
      sort: this.sort,
      onError: () => this.error.set('Impossible to load autoprimaries.'),
    }
  );
  /** The autoprimaries of the current page. */
  readonly autoprimaries = this.autoprimariesPage.items;
  readonly isLoading = this.autoprimariesPage.isLoading;
  readonly showCreateModal = signal(false);
  readonly isCreating = signal(false);
  readonly createError = signal<string | null>(null);

  readonly createModel = signal({ ip: '', nameserver: '', account: '' });
  readonly createForm = form(this.createModel, s => {
    required(s.ip, { message: 'The IP address is required' });
    required(s.nameserver, { message: 'The nameserver name is required' });
  });

  async load(): Promise<void> {
    this.error.set(null);
    await this.autoprimariesPage.reload();
  }

  openCreateModal(): void {
    this.createModel.set({ ip: '', nameserver: '', account: '' });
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
        const { ip, nameserver, account } = this.createModel();
        await this.autoprimariesApi.createAutoprimary({ ip, nameserver, account: account || null });
        this.showCreateModal.set(false);
        await this.load();
      } catch (err: unknown) {
        const httpErr = err as { error?: { detail?: string } };
        this.createError.set(
          httpErr?.error?.detail ?? 'Error occurred while creating the autoprimaire.'
        );
      } finally {
        this.isCreating.set(false);
      }
    });
  }

  async delete(ap: Autoprimary): Promise<void> {
    if (!confirm(`Delete the autoprimaire "${ap.ip} / ${ap.nameserver}" ?`)) return;
    try {
      await this.autoprimariesApi.deleteAutoprimary(ap.ip, ap.nameserver);
      await this.autoprimariesPage.reload();
    } catch {
      this.error.set(`Impossible to delete the autoprimaire "${ap.ip}".`);
    }
  }

  trackByKey(_: number, ap: Autoprimary): string {
    return `${ap.ip}:${ap.nameserver}`;
  }
}
