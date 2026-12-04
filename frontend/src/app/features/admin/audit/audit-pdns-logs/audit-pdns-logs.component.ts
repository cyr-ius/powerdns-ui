import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { TranslatePipe } from '@ngx-translate/core';
import { AuditService } from '../../../../core/services/audit.service';
import { PdnsLogEntry } from '../../../../shared/models/audit.model';

/** PowerDNS logs tab: the recent log messages of the server, with a text search. */
@Component({
  selector: 'app-audit-pdns-logs',
  imports: [TranslatePipe],
  templateUrl: './audit-pdns-logs.component.html',
  styleUrl: './audit-pdns-logs.component.css',
})
export class AuditPdnsLogsComponent implements OnInit {
  private readonly auditService = inject(AuditService);

  readonly pdnsLogs = signal<PdnsLogEntry[]>([]);
  readonly pdnsLoading = signal(false);
  readonly pdnsError = signal<string | null>(null);
  readonly pdnsSearch = signal('');
  readonly filteredPdnsLogs = computed(() => {
    const term = this.pdnsSearch().trim().toLowerCase();
    if (!term) return this.pdnsLogs();
    return this.pdnsLogs().filter(entry => entry.raw.toLowerCase().includes(term));
  });

  async ngOnInit(): Promise<void> {
    await this.loadPdnsLogs();
  }

  async loadPdnsLogs(): Promise<void> {
    this.pdnsLoading.set(true);
    this.pdnsError.set(null);
    try {
      this.pdnsLogs.set(await this.auditService.getPdnsLogs());
    } catch {
      this.pdnsError.set('Unable to load PDNS logs.');
    } finally {
      this.pdnsLoading.set(false);
    }
  }

  onPdnsSearchInput(value: string): void {
    this.pdnsSearch.set(value);
  }

  clearPdnsSearch(): void {
    this.pdnsSearch.set('');
  }

  pdnsLevelClass(prio: string | null): string {
    switch ((prio ?? '').toLowerCase()) {
      case 'error':
      case 'critical':
      case 'alert':
      case 'emergency':
        return 'level-error';
      case 'warning':
        return 'level-warning';
      case 'notice':
        return 'level-notice';
      case 'debug':
        return 'level-debug';
      default:
        return 'level-info';
    }
  }

  pdnsFields(entry: PdnsLogEntry): { key: string; value: string }[] {
    return Object.entries(entry.fields).map(([key, value]) => ({ key, value }));
  }
}
