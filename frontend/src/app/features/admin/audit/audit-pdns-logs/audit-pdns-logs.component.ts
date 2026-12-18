import {
  ChangeDetectionStrategy,
  Component,
  OnInit,
  computed,
  inject,
  linkedSignal,
  signal,
} from '@angular/core';
import { TranslatePipe } from '@ngx-translate/core';
import { AuditService } from '../../../../core/services/audit.service';
import { PdnsLogEntry } from '../../../../shared/models/audit.model';
import { PaginationComponent } from '../../../../shared/components/pagination/pagination.component';
import { SortHeaderComponent } from '../../../../shared/components/sort-header/sort-header.component';
import { TableSearchComponent } from '../../../../shared/components/table-search/table-search.component';
import { FillViewportDirective } from '../../../../shared/directives/fill-viewport.directive';
import { TableSort, matchesSearch } from '../../../../shared/utils/table-sort';

/** Severity rank of a PowerDNS log level: the higher, the more severe. */
const LEVEL_RANK: Readonly<Record<string, number>> = {
  debug: 0,
  info: 1,
  notice: 2,
  warning: 3,
  error: 4,
  critical: 5,
  alert: 6,
  emergency: 7,
};

/** A log line as the table shows it. */
interface PdnsLogRow {
  readonly entry: PdnsLogEntry;
  /** Sort key of the date: the ISO date, else the short syslog timestamp. */
  readonly sortDate: string | null;
  /** Date shown in the table, in the browser's locale. */
  readonly displayDate: string;
  readonly fields: readonly { key: string; value: string }[];
}

/** PowerDNS logs tab: the recent log messages of the server, in a sortable, filterable table. */
@Component({
  selector: 'app-audit-pdns-logs',
  imports: [
    TranslatePipe,
    SortHeaderComponent,
    TableSearchComponent,
    PaginationComponent,
    FillViewportDirective,
  ],
  templateUrl: './audit-pdns-logs.component.html',
  styleUrl: './audit-pdns-logs.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AuditPdnsLogsComponent implements OnInit {
  private readonly auditService = inject(AuditService);

  readonly pdnsLogs = signal<PdnsLogEntry[]>([]);
  readonly pdnsLoading = signal(false);
  readonly pdnsError = signal<string | null>(null);
  readonly pdnsSearch = signal('');
  readonly filterLevel = signal('');
  readonly filterSubsystem = signal('');

  readonly sort = new TableSort(
    'audit-pdns-logs',
    ['date', 'prio', 'subsystem', 'message', 'count'],
    { column: 'date', direction: 'desc' }
  );

  private readonly rows = computed<PdnsLogRow[]>(() =>
    this.pdnsLogs().map(entry => ({
      entry,
      sortDate: entry.date ?? entry.timestamp,
      displayDate: entry.date ? new Date(entry.date).toLocaleString() : (entry.timestamp ?? '—'),
      fields: Object.entries(entry.fields).map(([key, value]) => ({ key, value })),
    }))
  );

  /** The levels present in the logs, from the least to the most severe. */
  readonly levels = computed(() =>
    [...new Set(this.pdnsLogs().flatMap(e => (e.prio ? [e.prio] : [])))].sort(
      (a, b) => this.levelRank(a) - this.levelRank(b)
    )
  );

  /** The subsystems present in the logs, by name. */
  readonly subsystems = computed(() =>
    [...new Set(this.pdnsLogs().flatMap(e => (e.subsystem ? [e.subsystem] : [])))].sort()
  );

  readonly hasFilter = computed(
    () => !!this.pdnsSearch().trim() || !!this.filterLevel() || !!this.filterSubsystem()
  );

  /** The rows matching the search and the filters, in the order of the sorted column. */
  readonly visibleRows = computed(() => {
    const level = this.filterLevel();
    const subsystem = this.filterSubsystem();
    const search = this.pdnsSearch();
    return this.sort.sortRows(
      this.rows().filter(
        row =>
          (!level || row.entry.prio === level) &&
          (!subsystem || row.entry.subsystem === subsystem) &&
          matchesSearch(search, [row.entry.raw, row.displayDate])
      ),
      {
        date: row => row.sortDate,
        prio: row => (row.entry.prio ? this.levelRank(row.entry.prio) : null),
        subsystem: row => row.entry.subsystem,
        message: row => row.entry.message,
        count: row => row.entry.count,
      }
    );
  });

  readonly pageSize = 100;
  /** Current page, counted from 0: back to the first one when the rows shown change. */
  readonly page = linkedSignal({ source: this.visibleRows, computation: () => 0 });
  /** The rows of the current page. */
  readonly pageRows = computed(() => {
    const start = this.page() * this.pageSize;
    return this.visibleRows().slice(start, start + this.pageSize);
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

  resetFilters(): void {
    this.pdnsSearch.set('');
    this.filterLevel.set('');
    this.filterSubsystem.set('');
  }

  pdnsLevelClass(prio: string | null): string {
    const rank = this.levelRank(prio ?? '');
    if (rank >= LEVEL_RANK['error']) return 'text-bg-danger';
    if (rank === LEVEL_RANK['warning']) return 'text-bg-warning';
    if (rank === LEVEL_RANK['notice']) return 'text-bg-info';
    if (rank === LEVEL_RANK['debug']) return 'text-bg-light border';
    return 'text-bg-secondary';
  }

  private levelRank(prio: string): number {
    return LEVEL_RANK[prio.toLowerCase()] ?? LEVEL_RANK['info'];
  }
}
