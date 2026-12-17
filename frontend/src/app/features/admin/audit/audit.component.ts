import { Component, OnInit, effect, inject, signal, untracked } from '@angular/core';
import { AuditService } from '../../../core/services/audit.service';
import { AuditLog, SmtpSettings, SyslogSettings } from '../../../shared/models/audit.model';
import { TranslatePipe } from '@ngx-translate/core';
import { AuditEmailModalComponent } from './audit-email-modal/audit-email-modal.component';
import { actionLabel, resourceLabel } from './audit-labels';
import { AuditPdnsLogsComponent } from './audit-pdns-logs/audit-pdns-logs.component';
import { AuditSyslogModalComponent } from './audit-syslog-modal/audit-syslog-modal.component';
import { SortHeaderComponent } from '../../../shared/components/sort-header/sort-header.component';
import { TableSort } from '../../../shared/utils/table-sort';
import { FillViewportDirective } from '../../../shared/directives/fill-viewport.directive';

type Tab = 'audit' | 'pdns';

/** Audit page: the audit log of the application, the PowerDNS logs and the alert settings. */
@Component({
  selector: 'app-admin-audit',
  imports: [
    TranslatePipe,
    AuditPdnsLogsComponent,
    AuditEmailModalComponent,
    AuditSyslogModalComponent,
    SortHeaderComponent,
    FillViewportDirective,
  ],
  templateUrl: './audit.component.html',
  styleUrl: './audit.component.css',
})
export class AdminAuditComponent implements OnInit {
  private readonly auditService = inject(AuditService);

  readonly activeTab = signal<Tab>('audit');

  // Audit logs tab
  readonly logs = signal<AuditLog[]>([]);
  readonly isLoading = signal(false);
  readonly error = signal<string | null>(null);
  readonly totalCount = signal(0);

  // Filters
  readonly filterUsername = signal('');
  readonly filterAction = signal('');
  readonly filterResource = signal('');
  readonly filterStatus = signal('');
  readonly filterDateFrom = signal('');
  readonly filterDateTo = signal('');
  readonly page = signal(0);
  readonly pageSize = 50;
  /** Sorted by the server, over the whole log; newest first by default. */
  readonly sort = new TableSort(
    'audit',
    ['created_at', 'username', 'action', 'resource_type', 'resource_id', 'ip_address', 'status'],
    { column: 'created_at', direction: 'desc' }
  );

  // Syslog settings modal
  readonly showSyslogModal = signal(false);
  readonly syslogSettings = signal<SyslogSettings>({
    enabled: false,
    host: 'localhost',
    port: 514,
    protocol: 'udp',
    facility: 'local0',
    app_name: 'pdns-ui',
  });

  // Email audit modal
  readonly showEmailModal = signal(false);
  readonly smtpSettings = signal<SmtpSettings>({
    enabled: false,
    host: 'localhost',
    port: 587,
    username: '',
    password: '',
    password_set: false,
    from_email: '',
    recipient_email: '',
    use_tls: false,
    use_starttls: true,
    alert_actions: [],
    alert_resources: [],
    alert_statuses: [],
  });

  private usernameDebounce: ReturnType<typeof setTimeout> | null = null;

  onUsernameInput(value: string): void {
    this.filterUsername.set(value);
    if (this.usernameDebounce) clearTimeout(this.usernameDebounce);
    this.usernameDebounce = setTimeout(() => void this.applyFilters(), 400);
  }

  readonly actionLabel = actionLabel;
  readonly resourceLabel = resourceLabel;

  readonly statusClass = (s: string) =>
    s === 'success'
      ? 'bg-success-subtle text-success-emphasis'
      : 'bg-danger-subtle text-danger-emphasis';

  constructor() {
    // The first load, then every sort change: the log again from its first page.
    effect(() => {
      this.sort.column();
      this.sort.direction();
      untracked(() => {
        this.page.set(0);
        void this.loadLogs();
      });
    });
  }

  async ngOnInit(): Promise<void> {
    await Promise.all([this.loadSyslogSettings(), this.loadSmtpSettings()]);
  }

  async loadLogs(): Promise<void> {
    this.isLoading.set(true);
    this.error.set(null);
    try {
      const filters = this.buildFilters();
      const [logs, countRes] = await Promise.all([
        this.auditService.listAuditLogs({
          ...filters,
          skip: this.page() * this.pageSize,
          limit: this.pageSize,
          sort: this.sort.column(),
          order: this.sort.direction(),
        }),
        this.auditService.countAuditLogs(filters),
      ]);
      this.logs.set(logs);
      this.totalCount.set(countRes.count);
    } catch {
      this.error.set('Unable to load audit log.');
    } finally {
      this.isLoading.set(false);
    }
  }

  private buildFilters() {
    return {
      username: this.filterUsername() || undefined,
      action: this.filterAction() || undefined,
      resource_type: this.filterResource() || undefined,
      status: this.filterStatus() || undefined,
      date_from: this.filterDateFrom() || undefined,
      date_to: this.filterDateTo() || undefined,
    };
  }

  async applyFilters(): Promise<void> {
    this.page.set(0);
    await this.loadLogs();
  }

  async resetFilters(): Promise<void> {
    this.filterUsername.set('');
    this.filterAction.set('');
    this.filterResource.set('');
    this.filterStatus.set('');
    this.filterDateFrom.set('');
    this.filterDateTo.set('');
    this.page.set(0);
    await this.loadLogs();
  }

  get totalPages(): number {
    return Math.ceil(this.totalCount() / this.pageSize);
  }

  async prevPage(): Promise<void> {
    if (this.page() > 0) {
      this.page.update(p => p - 1);
      await this.loadLogs();
    }
  }

  async nextPage(): Promise<void> {
    if (this.page() < this.totalPages - 1) {
      this.page.update(p => p + 1);
      await this.loadLogs();
    }
  }

  formatDate(iso: string): string {
    return new Date(iso).toLocaleString('fr-FR');
  }

  // ── Syslog modal ────────────────────────────────────────────────────────────

  async loadSyslogSettings(): Promise<void> {
    try {
      const cfg = await this.auditService.getSyslogSettings();
      this.syslogSettings.set(cfg);
    } catch {
      // non-blocking
    }
  }

  openSyslogModal(): void {
    this.showSyslogModal.set(true);
  }

  // ── Email modal ──────────────────────────────────────────────────────────────

  async loadSmtpSettings(): Promise<void> {
    try {
      const cfg = await this.auditService.getSmtpSettings();
      this.smtpSettings.set(cfg);
    } catch {
      // non-blocking
    }
  }

  openEmailModal(): void {
    this.showEmailModal.set(true);
  }
}
