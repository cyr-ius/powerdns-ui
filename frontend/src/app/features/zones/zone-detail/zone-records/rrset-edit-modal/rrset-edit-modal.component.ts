import { Component, inject, input, linkedSignal, output, signal } from '@angular/core';
import { TranslatePipe } from '@ngx-translate/core';
import { PdnsService } from '../../../../../core/services/pdns.service';
import { ModalDirective } from '../../../../../shared/directives/modal.directive';
import { RRset } from '../../../../../shared/models/pdns.model';
import { ZoneDetailStore } from '../../zone-detail.store';

let nextRecordId = 0;

/** Modal that edits the TTL and the values of one RRset. */
@Component({
  selector: 'app-rrset-edit-modal',
  imports: [ModalDirective, TranslatePipe],
  templateUrl: './rrset-edit-modal.component.html',
  styleUrl: './rrset-edit-modal.component.css',
})
export class RrsetEditModalComponent {
  private readonly pdns = inject(PdnsService);
  private readonly store = inject(ZoneDetailStore);

  readonly rrset = input.required<RRset>();
  readonly closed = output<void>();

  readonly editTtl = linkedSignal(() => this.rrset().ttl);
  // Each line has a local id so that typing in it never re-creates the input.
  readonly editRecords = linkedSignal(() =>
    this.rrset().records.map(r => ({
      id: nextRecordId++,
      content: r.content,
      disabled: r.disabled,
    }))
  );
  readonly editError = signal<string | null>(null);
  readonly isSubmittingEdit = signal(false);

  updateEditRecord(index: number, content: string): void {
    this.editRecords.update(records =>
      records.map((r, i) => (i === index ? { ...r, content } : r))
    );
  }

  toggleEditRecordDisabled(index: number): void {
    this.editRecords.update(records =>
      records.map((r, i) => (i === index ? { ...r, disabled: !r.disabled } : r))
    );
  }

  removeEditRecord(index: number): void {
    this.editRecords.update(records => records.filter((_, i) => i !== index));
  }

  addEditRecord(): void {
    this.editRecords.update(records => [
      ...records,
      { id: nextRecordId++, content: '', disabled: false },
    ]);
  }

  async onSaveEdit(): Promise<void> {
    const rrset = this.rrset();
    if (this.editRecords().length === 0) {
      this.editError.set('At least one record is required.');
      return;
    }
    this.isSubmittingEdit.set(true);
    this.editError.set(null);
    try {
      await this.pdns.patchRRsets(this.store.zoneId, {
        rrsets: [
          {
            changetype: 'REPLACE',
            name: rrset.name,
            type: rrset.type,
            ttl: this.editTtl(),
            records: this.editRecords().map(({ content, disabled }) => ({ content, disabled })),
          },
        ],
      });
      this.closed.emit();
      await this.store.loadZone();
    } catch {
      this.editError.set('Error occurred while modifying the record.');
    } finally {
      this.isSubmittingEdit.set(false);
    }
  }
}
