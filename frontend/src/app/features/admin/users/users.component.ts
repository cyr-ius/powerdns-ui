import { Component, inject, OnInit, signal, computed } from '@angular/core';
import { form, FormField, required, submit, validate } from '@angular/forms/signals';
import { AdminService } from '../../../core/services/admin.service';
import { AdminUser } from '../../../shared/models/admin.model';
import { TranslatePipe } from '@ngx-translate/core';
import { PasswordPolicyComponent } from '../../../shared/components/password-policy/password-policy.component';
import { passwordMeetsPolicy } from '../../../shared/utils/password-policy';
import { ModalDirective } from '../../../shared/directives/modal.directive';
import { SortHeaderComponent } from '../../../shared/components/sort-header/sort-header.component';
import { TableSearchComponent } from '../../../shared/components/table-search/table-search.component';
import { TableSort, matchesSearch } from '../../../shared/utils/table-sort';

@Component({
  selector: 'app-admin-users',
  imports: [
    ModalDirective,
    FormField,
    TranslatePipe,
    PasswordPolicyComponent,
    SortHeaderComponent,
    TableSearchComponent,
  ],
  templateUrl: './users.component.html',
  styleUrl: './users.component.css',
})
export class AdminUsersComponent implements OnInit {
  private readonly adminService = inject(AdminService);

  readonly users = signal<AdminUser[]>([]);
  readonly sort = new TableSort(
    'users',
    ['username', 'email', 'auth', 'role', 'accounts', 'status'],
    { column: 'username', direction: 'asc' }
  );
  readonly search = signal('');
  /** The rows matching the search, in the order of the sorted column. */
  readonly visibleUsers = computed(() =>
    this.sort.sortRows(
      this.users().filter((u: AdminUser) =>
        matchesSearch(this.search(), [u.username, u.email, ...u.accounts])
      ),
      {
        username: u => u.username,
        email: u => u.email,
        auth: u => u.is_oidc,
        role: u => u.is_admin,
        accounts: u => u.accounts.join(', '),
        status: u => u.is_active,
      }
    )
  );
  readonly isLoading = signal(false);
  readonly error = signal<string | null>(null);

  // Create user modal
  readonly showCreateModal = signal(false);
  readonly isCreating = signal(false);
  readonly createError = signal<string | null>(null);
  readonly createModel = signal({ username: '', password: '', email: '', is_admin: false });
  readonly createForm = form(this.createModel, s => {
    required(s.username, { message: 'USERS.USERNAME_REQUIRED' });
    required(s.password, { message: 'USERS.PASSWORD_REQUIRED' });
    validate(s.password, ({ value }) =>
      passwordMeetsPolicy(value())
        ? null
        : { kind: 'passwordPolicy', message: 'PASSWORD_POLICY.NOT_MET' }
    );
  });

  // Reset password modal
  readonly showResetModal = signal(false);
  readonly resetTarget = signal<AdminUser | null>(null);
  readonly isResetting = signal(false);
  readonly resetError = signal<string | null>(null);
  readonly resetModel = signal({ password: '', confirm: '' });
  readonly resetForm = form(this.resetModel, s => {
    required(s.password, { message: 'USERS.NEW_PASSWORD_REQUIRED' });
    validate(s.password, ({ value }) =>
      passwordMeetsPolicy(value())
        ? null
        : { kind: 'passwordPolicy', message: 'PASSWORD_POLICY.NOT_MET' }
    );
    required(s.confirm, { message: 'USERS.CONFIRM_REQUIRED' });
  });

  // Delete confirm
  readonly deleteTarget = signal<AdminUser | null>(null);
  readonly isDeleting = signal(false);

  readonly authBadge = (u: AdminUser) => (u.is_oidc ? 'SSO' : 'Local');
  readonly authBadgeClass = (u: AdminUser) => (u.is_oidc ? 'bg-info' : 'bg-secondary');

  async ngOnInit(): Promise<void> {
    await this.load();
  }

  async load(): Promise<void> {
    this.isLoading.set(true);
    this.error.set(null);
    try {
      this.users.set(await this.adminService.listUsers());
    } catch {
      this.error.set('Impossible to load users.');
    } finally {
      this.isLoading.set(false);
    }
  }

  openCreate(): void {
    this.createModel.set({ username: '', password: '', email: '', is_admin: false });
    this.createError.set(null);
    this.showCreateModal.set(true);
  }

  onCreateSubmit(): void {
    submit(this.createForm, async () => {
      this.isCreating.set(true);
      this.createError.set(null);
      try {
        const { username, password, email, is_admin } = this.createModel();
        await this.adminService.createUser({ username, password, email: email || null, is_admin });
        this.showCreateModal.set(false);
        await this.load();
      } catch (err: unknown) {
        const detail = (err as { error?: { detail?: string } })?.error?.detail;
        this.createError.set(detail ?? 'USERS.CREATE_ERROR');
      } finally {
        this.isCreating.set(false);
      }
    });
  }

  async toggleActive(user: AdminUser): Promise<void> {
    try {
      const updated = await this.adminService.updateUser(user.id, { is_active: !user.is_active });
      this.users.update(list => list.map(u => (u.id === updated.id ? updated : u)));
    } catch {
      this.error.set('Impossible to modify the status.');
    }
  }

  async toggleAdmin(user: AdminUser): Promise<void> {
    try {
      const updated = await this.adminService.updateUser(user.id, { is_admin: !user.is_admin });
      this.users.update(list => list.map(u => (u.id === updated.id ? updated : u)));
    } catch {
      this.error.set('Impossible to modify the role.');
    }
  }

  openReset(user: AdminUser): void {
    this.resetTarget.set(user);
    this.resetModel.set({ password: '', confirm: '' });
    this.resetError.set(null);
    this.showResetModal.set(true);
  }

  onResetSubmit(): void {
    submit(this.resetForm, async () => {
      const { password, confirm } = this.resetModel();
      if (password !== confirm) {
        this.resetError.set('PASSWORD_POLICY.MISMATCH');
        return;
      }
      this.isResetting.set(true);
      this.resetError.set(null);
      try {
        await this.adminService.resetPassword(this.resetTarget()!.id, password);
        this.showResetModal.set(false);
      } catch (err: unknown) {
        const detail = (err as { error?: { detail?: string } })?.error?.detail;
        this.resetError.set(detail ?? 'USERS.RESET_ERROR');
      } finally {
        this.isResetting.set(false);
      }
    });
  }

  confirmDelete(user: AdminUser): void {
    this.deleteTarget.set(user);
  }

  async doDelete(): Promise<void> {
    const user = this.deleteTarget();
    if (!user) return;
    this.isDeleting.set(true);
    try {
      await this.adminService.deleteUser(user.id);
      this.deleteTarget.set(null);
      await this.load();
    } catch (err: unknown) {
      const detail = (err as { error?: { detail?: string } })?.error?.detail;
      this.error.set(detail ?? 'Error occurred while deleting the user');
      this.deleteTarget.set(null);
    } finally {
      this.isDeleting.set(false);
    }
  }
}
