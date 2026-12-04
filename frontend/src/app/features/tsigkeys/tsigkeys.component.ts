import { Component, inject, signal } from '@angular/core';
import { form, FormField, pattern, required, submit } from '@angular/forms/signals';
import { TsigKeysService } from '../../core/services/tsig-keys.service';
import { PaginationComponent } from '../../shared/components/pagination/pagination.component';
import { TsigKey } from '../../shared/models/pdns.model';
import { ServerPage } from '../../shared/utils/server-page';
import { TranslatePipe } from '@ngx-translate/core';
import { ModalDirective } from '../../shared/directives/modal.directive';
import { SortHeaderComponent } from '../../shared/components/sort-header/sort-header.component';
import { TableSearchComponent } from '../../shared/components/table-search/table-search.component';
import { TableSort } from '../../shared/utils/table-sort';

const TSIG_ALGORITHMS = [
  'hmac-sha256',
  'hmac-sha512',
  'hmac-sha384',
  'hmac-sha224',
  'hmac-sha1',
  'hmac-md5',
];

@Component({
  selector: 'app-tsigkeys',
  imports: [
    ModalDirective,
    FormField,
    TranslatePipe,
    PaginationComponent,
    SortHeaderComponent,
    TableSearchComponent,
  ],
  templateUrl: './tsigkeys.component.html',
  styleUrl: './tsigkeys.component.css',
})
export class TsigKeysComponent {
  private readonly tsigKeysApi = inject(TsigKeysService);

  readonly error = signal<string | null>(null);
  readonly sort = new TableSort('tsigkeys', ['name', 'algorithm', 'id'], {
    column: 'name',
    direction: 'asc',
  });
  readonly keysPage = new ServerPage<TsigKey>(query => this.tsigKeysApi.getTsigKeysPage(query), {
    sort: this.sort,
    onError: () => this.error.set('Impossible de charger les clés TSIG.'),
  });
  /** The keys of the current page. */
  readonly keys = this.keysPage.items;
  readonly isLoading = this.keysPage.isLoading;
  readonly showCreateModal = signal(false);
  readonly isCreating = signal(false);
  readonly createError = signal<string | null>(null);
  readonly revealedKey = signal<string | null>(null);
  readonly revealedId = signal<string | null>(null);
  readonly isRevealing = signal(false);

  readonly algorithms = TSIG_ALGORITHMS;

  readonly createModel = signal({
    name: '',
    algorithm: 'hmac-sha256',
    secret: '',
  });
  readonly createForm = form(this.createModel, s => {
    required(s.name, { message: 'TSIGKEYS.NAME_REQUIRED' });
    pattern(s.name, /^[a-zA-Z0-9._-]+$/, { message: 'TSIGKEYS.NAME_PATTERN' });
  });

  async loadKeys(): Promise<void> {
    this.error.set(null);
    await this.keysPage.reload();
  }

  openCreateModal(): void {
    this.createModel.set({ name: '', algorithm: 'hmac-sha256', secret: '' });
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
        const { name, algorithm, secret } = this.createModel();
        await this.tsigKeysApi.createTsigKey({
          name,
          algorithm,
          key: secret.trim() || undefined,
        });
        this.showCreateModal.set(false);
        await this.loadKeys();
      } catch (err: unknown) {
        const httpErr = err as { error?: { detail?: string } };
        this.createError.set(
          httpErr?.error?.detail ?? 'Erreur lors de la création de la clé TSIG.'
        );
      } finally {
        this.isCreating.set(false);
      }
    });
  }

  async revealKey(key: TsigKey): Promise<void> {
    if (this.revealedId() === key.id) {
      this.revealedId.set(null);
      this.revealedKey.set(null);
      return;
    }
    this.isRevealing.set(true);
    try {
      const detail = await this.tsigKeysApi.getTsigKey(key.id);
      this.revealedId.set(key.id);
      this.revealedKey.set(detail.key ?? '(vide)');
    } catch {
      this.error.set('Impossible de récupérer le secret de la clé.');
    } finally {
      this.isRevealing.set(false);
    }
  }

  async deleteKey(key: TsigKey): Promise<void> {
    if (!confirm(`Supprimer la clé TSIG "${key.name}" ? Cette action est irréversible.`)) return;
    try {
      await this.tsigKeysApi.deleteTsigKey(key.id);
      if (this.revealedId() === key.id) {
        this.revealedId.set(null);
        this.revealedKey.set(null);
      }
      await this.keysPage.reload();
    } catch {
      this.error.set(`Impossible de supprimer la clé "${key.name}".`);
    }
  }

  trackById(_: number, key: TsigKey): string {
    return key.id;
  }
}
