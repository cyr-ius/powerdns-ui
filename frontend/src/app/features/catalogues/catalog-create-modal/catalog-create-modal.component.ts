import { Component, computed, inject, input, output, signal } from '@angular/core';
import { form, FormField, required, submit, validate } from '@angular/forms/signals';
import { TranslatePipe } from '@ngx-translate/core';
import { CataloguesService } from '../../../core/services/catalogues.service';
import { ModalDirective } from '../../../shared/directives/modal.directive';

/**
 * Modal that creates a catalog zone: a producer (with its name servers) or a
 * consumer (with the primaries it receives the catalog from, required).
 */
@Component({
  selector: 'app-catalog-create-modal',
  imports: [ModalDirective, FormField, TranslatePipe],
  templateUrl: './catalog-create-modal.component.html',
  styleUrl: './catalog-create-modal.component.css',
})
export class CatalogCreateModalComponent {
  private readonly catalogsApi = inject(CataloguesService);

  readonly kind = input.required<'Producer' | 'Consumer'>();
  readonly accounts = input<string[]>([]);
  readonly created = output<void>();
  readonly closed = output<void>();

  readonly isConsumer = computed(() => this.kind() === 'Consumer');
  readonly createError = signal<string | null>(null);
  readonly isCreating = signal(false);

  // servers: the name servers of a producer, the primaries of a consumer.
  readonly createModel = signal({ name: '', servers: '', account: '' });
  readonly createForm = form(this.createModel, s => {
    required(s.name, { message: 'The catalog name is required' });
    validate(s.servers, ({ value }) =>
      this.isConsumer() && !value().trim()
        ? { kind: 'required', message: 'At least one master server is required' }
        : null
    );
  });

  onCreate(): void {
    submit(this.createForm, async () => {
      this.isCreating.set(true);
      this.createError.set(null);
      try {
        const { name, servers, account } = this.createModel();
        const list = servers
          .split(',')
          .map(s => s.trim())
          .filter(s => s.length > 0);
        const zone = {
          name,
          kind: this.kind(),
          nameservers: this.isConsumer() ? [] : list,
          masters: this.isConsumer() ? list : [],
          account: account || undefined,
        };
        await (this.isConsumer()
          ? this.catalogsApi.createConsumer(zone)
          : this.catalogsApi.createCatalogue(zone));
        this.created.emit();
      } catch {
        this.createError.set(
          this.isConsumer()
            ? 'Error occurred while creating the consumer catalog zone.'
            : 'Error occurred while creating the catalogue.'
        );
      } finally {
        this.isCreating.set(false);
      }
    });
  }
}
