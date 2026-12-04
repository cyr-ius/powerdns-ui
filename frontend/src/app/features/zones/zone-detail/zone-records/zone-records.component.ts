import { Component, computed, inject, linkedSignal, signal } from '@angular/core';
import { form, FormField } from '@angular/forms/signals';
import { TranslatePipe } from '@ngx-translate/core';
import { PdnsService } from '../../../../core/services/pdns.service';
import { RRset } from '../../../../shared/models/pdns.model';
import { ZoneDetailStore } from '../zone-detail.store';

import { RecordAddModalComponent } from './record-add-modal/record-add-modal.component';
import { RrsetEditModalComponent } from './rrset-edit-modal/rrset-edit-modal.component';

/** Records tab: list, add, edit and delete the RRsets of the zone. */
@Component({
  selector: 'app-zone-records',
  imports: [FormField, TranslatePipe, RecordAddModalComponent, RrsetEditModalComponent],
  templateUrl: './zone-records.component.html',
  styleUrl: './zone-records.component.css',
  host: { class: 'd-block' },
})
export class ZoneRecordsComponent {
  private readonly pdns = inject(PdnsService);
  private readonly store = inject(ZoneDetailStore);

  readonly zone = this.store.zone;
  readonly error = this.store.error;
  readonly canWrite = this.store.canWrite;

  // ── Sorting and pagination ────────────────────────────────────────────────
  readonly sortColumn = signal<'name' | 'type' | 'ttl'>('name');
  readonly sortDirection = signal<'asc' | 'desc'>('asc');

  // ── Filter ────────────────────────────────────────────────────────────────
  readonly filterModel = signal({ filter: '' });
  readonly filterForm = form(this.filterModel);
  readonly filteredRRsets = computed(() => {
    const rrsets = this.zone()?.rrsets ?? [];
    const q = this.filterModel().filter.trim().toLowerCase();
    if (!q) return rrsets;
    return rrsets.filter(rrset =>
      [rrset.name, rrset.type, ...rrset.records.map(r => r.content)].some(value =>
        value.toLowerCase().includes(q)
      )
    );
  });

  readonly recordsPageSize = 20;
  // Back to the first page whenever the zone is reloaded or the filter changes.
  readonly recordsPage = linkedSignal({ source: this.filteredRRsets, computation: () => 1 });
  readonly recordsTotalPages = computed(() =>
    Math.max(1, Math.ceil(this.filteredRRsets().length / this.recordsPageSize))
  );
  readonly sortedRRsets = computed(() => {
    const rrsets = [...this.filteredRRsets()];
    const col = this.sortColumn();
    const dir = this.sortDirection() === 'asc' ? 1 : -1;
    rrsets.sort((a, b) => String(a[col] ?? '').localeCompare(String(b[col] ?? '')) * dir);
    return rrsets;
  });
  readonly pagedRRsets = computed(() => {
    const rrsets = this.sortedRRsets();
    const start = (this.recordsPage() - 1) * this.recordsPageSize;
    return rrsets.slice(start, start + this.recordsPageSize);
  });

  readonly showRecordModal = signal(false);
  readonly editingRRset = signal<RRset | null>(null);

  openRecordModal(): void {
    this.showRecordModal.set(true);
  }

  async pruneRecordValue(
    rrset: RRset,
    record: { content: string; disabled: boolean }
  ): Promise<void> {
    if (!confirm(`Supprimer la valeur "${record.content}" de "${rrset.name}" (${rrset.type}) ?`))
      return;
    try {
      await this.pdns.patchRRsets(this.store.zoneId, {
        rrsets: [
          {
            changetype: 'PRUNE',
            name: rrset.name,
            type: rrset.type,
            ttl: rrset.ttl,
            records: [record],
          },
        ],
      });
      await this.store.loadZone();
    } catch {
      this.error.set('Unable to delete this value.');
    }
  }

  async deleteRRset(rrset: RRset): Promise<void> {
    if (!confirm(`Supprimer l'enregistrement "${rrset.name}" (${rrset.type}) ?`)) return;
    try {
      await this.pdns.patchRRsets(this.store.zoneId, {
        rrsets: [{ changetype: 'DELETE', name: rrset.name, type: rrset.type }],
      });
      await this.store.loadZone();
    } catch {
      this.error.set('Unable to delete the record.');
    }
  }

  openEditModal(rrset: RRset): void {
    this.editingRRset.set(rrset);
  }

  ariaSort(col: 'name' | 'type' | 'ttl'): 'ascending' | 'descending' | 'none' {
    if (this.sortColumn() !== col) return 'none';
    return this.sortDirection() === 'asc' ? 'ascending' : 'descending';
  }

  sortBy(col: 'name' | 'type' | 'ttl'): void {
    if (this.sortColumn() === col) {
      this.sortDirection.set(this.sortDirection() === 'asc' ? 'desc' : 'asc');
    } else {
      this.sortColumn.set(col);
      this.sortDirection.set('asc');
    }
    this.recordsPage.set(1);
  }

  async toggleRecordDisabled(rrset: RRset, recIndex: number): Promise<void> {
    const records = rrset.records.map((r, i) =>
      i === recIndex ? { ...r, disabled: !r.disabled } : r
    );
    try {
      await this.pdns.patchRRsets(this.store.zoneId, {
        rrsets: [
          {
            changetype: 'REPLACE',
            name: rrset.name,
            type: rrset.type,
            ttl: rrset.ttl,
            records,
          },
        ],
      });
      await this.store.loadZone();
    } catch {
      this.error.set("Unable to modify the record's status.");
    }
  }

  goToPage(page: number): void {
    const p = Math.max(1, Math.min(page, this.recordsTotalPages()));
    this.recordsPage.set(p);
  }

  pageRange(): number[] {
    const total = this.recordsTotalPages();
    const current = this.recordsPage();
    const delta = 2;
    const range: number[] = [];
    for (let i = Math.max(1, current - delta); i <= Math.min(total, current + delta); i++) {
      range.push(i);
    }
    return range;
  }

  trackByRRset(_: number, rrset: RRset): string {
    return `${rrset.name}-${rrset.type}`;
  }
}
