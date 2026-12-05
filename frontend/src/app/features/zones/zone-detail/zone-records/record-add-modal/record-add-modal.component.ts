import {
  afterNextRender,
  Component,
  computed,
  ElementRef,
  inject,
  output,
  signal,
  viewChild,
} from '@angular/core';
import { form, FormField, required, submit } from '@angular/forms/signals';
import { TranslatePipe } from '@ngx-translate/core';
import { PdnsService } from '../../../../../core/services/pdns.service';
import { ModalDirective } from '../../../../../shared/directives/modal.directive';
import { buildPtrName, findBestReverseZone } from '../../../../../shared/utils/dns-reverse.utils';
import { ZoneDetailStore } from '../../zone-detail.store';

const ALL_DNS_TYPES = [
  'A',
  'AAAA',
  'CAA',
  'CNAME',
  'DNAME',
  'LOC',
  'MX',
  'NS',
  'PTR',
  'SOA',
  'SPF',
  'SRV',
  'TXT',
];

/** Modal that adds a record to the zone, and its PTR when automatic reverse is on. */
@Component({
  selector: 'app-record-add-modal',
  imports: [ModalDirective, FormField, TranslatePipe],
  templateUrl: './record-add-modal.component.html',
  styleUrl: './record-add-modal.component.css',
})
export class RecordAddModalComponent {
  private readonly pdns = inject(PdnsService);
  private readonly store = inject(ZoneDetailStore);

  readonly closed = output<void>();

  readonly autoReverseEnabled = this.store.autoReverseEnabled;
  readonly dnsTypes = computed(() =>
    this.store.zoneRecordTypes().length > 0 ? this.store.zoneRecordTypes() : ALL_DNS_TYPES
  );
  readonly isSubmittingRecord = signal(false);
  readonly recordError = signal<string | null>(null);
  private readonly nameInput = viewChild<ElementRef<HTMLInputElement>>('nameInput');

  // The name starts with the zone name: the caret goes before it, to type the host.
  readonly recordModel = signal({
    name: this.store.zone()?.name ?? '',
    type: 'A',
    ttl: 3600,
    content: '',
  });
  readonly recordForm = form(this.recordModel, s => {
    required(s.name);
    required(s.content);
  });

  readonly reverseZoneForCurrentRecord = computed(() => {
    const { type, content } = this.recordModel();
    if (type !== 'A' && type !== 'AAAA') return null;
    if (!content.trim()) return null;
    return findBestReverseZone(content, this.store.allZones());
  });

  constructor() {
    afterNextRender(() => this.nameInput()?.nativeElement.setSelectionRange(0, 0));
  }

  onAddRecord(): void {
    submit(this.recordForm, async () => {
      this.isSubmittingRecord.set(true);
      this.recordError.set(null);
      try {
        const { name, type, ttl, content } = this.recordModel();
        const normalizedName = name.endsWith('.') ? name : `${name}.`;
        await this.pdns.patchRRsets(this.store.zoneId, {
          rrsets: [
            {
              changetype: 'EXTEND',
              name: normalizedName,
              type,
              ttl,
              records: [{ content, disabled: false }],
            },
          ],
        });

        if (this.autoReverseEnabled() && (type === 'A' || type === 'AAAA')) {
          await this.tryCreatePtrRecord(content, normalizedName, ttl);
        }

        this.closed.emit();
        await this.store.loadZone();
      } catch {
        this.recordError.set('Error occurred while adding the record.');
      } finally {
        this.isSubmittingRecord.set(false);
      }
    });
  }

  private async tryCreatePtrRecord(ip: string, hostname: string, ttl: number): Promise<void> {
    const reverseZone = findBestReverseZone(ip, this.store.allZones());
    if (!reverseZone) return;
    const ptrName = buildPtrName(ip);
    try {
      await this.pdns.patchRRsets(reverseZone.id, {
        rrsets: [
          {
            changetype: 'EXTEND',
            name: ptrName,
            type: 'PTR',
            ttl,
            records: [{ content: hostname, disabled: false }],
          },
        ],
      });
    } catch {
      this.store.actionMessage.set({
        type: 'error',
        text: `PTR not created in ${reverseZone.name} — check permissions for this zone.`,
      });
    }
  }
}
