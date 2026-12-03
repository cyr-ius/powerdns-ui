import { ChangeDetectionStrategy, Component, computed, input, model } from '@angular/core';
import { TranslatePipe } from '@ngx-translate/core';

/** Previous / next pagination of a server-side list, with the range shown. */
@Component({
  selector: 'app-pagination',
  imports: [TranslatePipe],
  templateUrl: './pagination.component.html',
  styleUrl: './pagination.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { class: 'd-block' },
})
export class PaginationComponent {
  /** Number of items matching the list, all pages included. */
  readonly total = input.required<number>();
  readonly pageSize = input.required<number>();
  /** Current page, counted from 0. */
  readonly page = model.required<number>();

  protected readonly pageCount = computed(() =>
    Math.max(1, Math.ceil(this.total() / this.pageSize()))
  );
  protected readonly from = computed(() =>
    this.total() === 0 ? 0 : this.page() * this.pageSize() + 1
  );
  protected readonly to = computed(() =>
    Math.min(this.total(), (this.page() + 1) * this.pageSize())
  );
  protected readonly hasPrevious = computed(() => this.page() > 0);
  protected readonly hasNext = computed(() => this.page() + 1 < this.pageCount());

  protected previous(): void {
    if (this.hasPrevious()) this.page.update(p => p - 1);
  }

  protected next(): void {
    if (this.hasNext()) this.page.update(p => p + 1);
  }
}
