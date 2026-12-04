import { DatePipe } from '@angular/common';
import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { form, FormField } from '@angular/forms/signals';
import { TranslatePipe } from '@ngx-translate/core';
import { AdminService } from '../../core/services/admin.service';
import { AcmeApiKey, AcmeKeysService } from '../../core/services/acme-keys.service';
import { AdminUser } from '../../shared/models/admin.model';
import { ModalDirective } from '../../shared/directives/modal.directive';
import { SortHeaderComponent } from '../../shared/components/sort-header/sort-header.component';
import { TableSearchComponent } from '../../shared/components/table-search/table-search.component';
import { TableSort, matchesSearch } from '../../shared/utils/table-sort';

@Component({
  selector: 'app-acme-keys',
  imports: [
    ModalDirective,
    DatePipe,
    TranslatePipe,
    FormField,
    SortHeaderComponent,
    TableSearchComponent,
  ],
  templateUrl: './acme-keys.component.html',
  styleUrl: './acme-keys.component.css',
})
export class AcmeKeysComponent implements OnInit {
  private readonly acmeKeys = inject(AcmeKeysService);
  private readonly adminService = inject(AdminService);

  readonly keys = signal<AcmeApiKey[]>([]);
  readonly sort = new TableSort(
    'acme-keys',
    ['owner', 'name', 'prefix', 'zones', 'comment', 'created', 'last_used'],
    { column: 'name', direction: 'asc' }
  );
  readonly search = signal('');
  /** The rows matching the search, in the order of the sorted column. */
  readonly visibleKeys = computed(() =>
    this.sort.sortRows(
      this.keys().filter(k =>
        matchesSearch(this.search(), [k.username, k.name, k.key_prefix, k.comment, ...k.zones])
      ),
      {
        owner: k => k.username,
        name: k => k.name,
        prefix: k => k.key_prefix,
        zones: k => k.zones.join(', '),
        comment: k => k.comment,
        created: k => k.created_at,
        last_used: k => k.last_used_at,
      }
    )
  );
  readonly allUsers = signal<AdminUser[]>([]);
  readonly isLoading = signal(false);
  readonly error = signal<string | null>(null);
  readonly hasOrphans = computed(() => this.keys().some(k => !k.username));

  // Reassign owner modal
  readonly reassignTarget = signal<AcmeApiKey | null>(null);
  // A select holds strings: '' while no owner is chosen.
  readonly reassignModel = signal({ userId: '' });
  readonly reassignForm = form(this.reassignModel);
  readonly reassignUserId = computed(() => {
    const id = this.reassignModel().userId;
    return id === '' ? null : Number(id);
  });
  readonly isReassigning = signal(false);
  readonly reassignError = signal<string | null>(null);

  async ngOnInit(): Promise<void> {
    await this.loadKeys();
  }

  async loadKeys(): Promise<void> {
    this.isLoading.set(true);
    this.error.set(null);
    try {
      const [keys, users] = await Promise.all([
        this.acmeKeys.listAllKeys(),
        this.adminService.listUsers(),
      ]);
      this.keys.set(keys);
      this.allUsers.set(users);
    } catch {
      this.error.set('APIKEYS.LOAD_ERROR');
    } finally {
      this.isLoading.set(false);
    }
  }

  async deleteKey(key: AcmeApiKey): Promise<void> {
    if (!confirm(`Supprimer la clé "${key.name}" (${key.username}) ?`)) return;
    try {
      await this.acmeKeys.deleteKey(key.id);
      this.keys.update(list => list.filter(k => k.id !== key.id));
    } catch {
      this.error.set('APIKEYS.DELETE_ERROR');
    }
  }

  openReassign(key: AcmeApiKey): void {
    this.reassignTarget.set(key);
    this.reassignModel.set({ userId: key.user_id == null ? '' : String(key.user_id) });
    this.reassignError.set(null);
  }

  closeReassign(): void {
    this.reassignTarget.set(null);
  }

  async saveReassign(): Promise<void> {
    const key = this.reassignTarget();
    const userId = this.reassignUserId();
    if (!key || userId === null) return;
    this.isReassigning.set(true);
    this.reassignError.set(null);
    try {
      const updated = await this.acmeKeys.reassignOwner(key.id, userId);
      this.keys.update(list => list.map(k => (k.id === key.id ? updated : k)));
      this.reassignTarget.set(null);
    } catch {
      this.reassignError.set('APIKEYS.REASSIGN_ERROR');
    } finally {
      this.isReassigning.set(false);
    }
  }

  trackById(_: number, key: AcmeApiKey): number {
    return key.id;
  }
}
