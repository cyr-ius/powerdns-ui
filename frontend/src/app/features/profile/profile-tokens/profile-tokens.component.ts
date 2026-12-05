import { DatePipe } from '@angular/common';
import { Component, inject, signal, computed } from '@angular/core';
import { form, FormField, submit } from '@angular/forms/signals';
import { TranslatePipe } from '@ngx-translate/core';
import { AppInfoService } from '../../../core/services/app-info.service';
import {
  PersonalAccessToken,
  PersonalAccessTokenCreated,
  TokensService,
} from '../../../core/services/tokens.service';
import { ModalDirective } from '../../../shared/directives/modal.directive';
import { ProfileTokensStore } from './profile-tokens.store';
import { TokenCreateModalComponent } from './token-create-modal/token-create-modal.component';
import { SortHeaderComponent } from '../../../shared/components/sort-header/sort-header.component';
import { TableSearchComponent } from '../../../shared/components/table-search/table-search.component';
import { TableSort, matchesSearch } from '../../../shared/utils/table-sort';

/** Personal access tokens tab: list, create (shown once), edit and revoke the tokens. */
@Component({
  selector: 'app-profile-tokens',
  imports: [
    ModalDirective,
    DatePipe,
    FormField,
    TranslatePipe,
    TokenCreateModalComponent,
    SortHeaderComponent,
    TableSearchComponent,
  ],
  templateUrl: './profile-tokens.component.html',
  styleUrl: './profile-tokens.component.css',
})
export class ProfileTokensComponent {
  readonly appInfoSvc = inject(AppInfoService);
  private readonly tokensSvc = inject(TokensService);
  private readonly store = inject(ProfileTokensStore);

  readonly keys = this.store.keys;
  readonly sort = new TableSort(
    'tokens',
    ['name', 'prefix', 'comment', 'created', 'expires', 'last_used'],
    { column: 'name', direction: 'asc' }
  );
  readonly search = signal('');
  /** The rows matching the search, in the order of the sorted column. */
  readonly visibleKeys = computed(() =>
    this.sort.sortRows(
      this.keys().filter(t => matchesSearch(this.search(), [t.name, t.token_prefix, t.comment])),
      {
        name: t => t.name,
        prefix: t => t.token_prefix,
        comment: t => t.comment,
        created: t => t.created_at,
        expires: t => t.expires_at,
        last_used: t => t.last_used_at,
      }
    )
  );
  readonly isLoadingKeys = this.store.isLoading;
  readonly keysError = this.store.error;
  readonly expiredKeysCount = this.store.expiredCount;

  readonly showCreateModal = signal(false);
  readonly createdKey = signal<string | null>(null);
  readonly copied = signal(false);

  readonly editingKeyData = signal<PersonalAccessToken | null>(null);
  readonly isEditing = signal(false);
  readonly editError = signal<string | null>(null);
  readonly editModel = signal({ comment: '' });
  readonly editForm = form(this.editModel, () => {});

  loadApiKeys(): Promise<void> {
    return this.store.load();
  }

  openCreateModal(): void {
    this.showCreateModal.set(true);
  }

  onCreated(created: PersonalAccessTokenCreated): void {
    this.showCreateModal.set(false);
    this.keys.update(list => [...list, created]);
    this.createdKey.set(created.token);
  }

  closeCreatedKeyModal(): void {
    this.createdKey.set(null);
    this.copied.set(false);
  }

  async copyKey(): Promise<void> {
    const key = this.createdKey();
    if (!key) return;
    await navigator.clipboard.writeText(key);
    this.copied.set(true);
    setTimeout(() => this.copied.set(false), 2000);
  }

  openEditModal(key: PersonalAccessToken): void {
    this.editingKeyData.set(key);
    this.editModel.set({ comment: key.comment ?? '' });
    this.editError.set(null);
  }

  closeEditModal(): void {
    this.editingKeyData.set(null);
  }

  onEditKey(): void {
    submit(this.editForm, async () => {
      const key = this.editingKeyData();
      if (!key) return;
      this.isEditing.set(true);
      this.editError.set(null);
      try {
        const { comment } = this.editModel();
        const updated = await this.tokensSvc.updateToken(key.id, comment.trim() || null);
        this.keys.update(list => list.map(k => (k.id === updated.id ? updated : k)));
        this.editingKeyData.set(null);
      } catch {
        this.editError.set('TOKENS.EDIT_ERROR');
      } finally {
        this.isEditing.set(false);
      }
    });
  }

  async deleteKey(key: PersonalAccessToken): Promise<void> {
    if (!confirm(`Supprimer le jeton "${key.name}" ?`)) return;
    try {
      await this.tokensSvc.deleteToken(key.id);
      this.keys.update(list => list.filter(k => k.id !== key.id));
    } catch {
      this.keysError.set('TOKENS.DELETE_ERROR');
    }
  }
}
