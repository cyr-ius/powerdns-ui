import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { TableSort } from '../../utils/table-sort';

/**
 * A sortable column header: `<th appSortHeader="name" [sort]="sort">Name</th>`.
 *
 * The header is a button that sorts the table by its column; an arrow shows
 * the direction of the sorted column, and aria-sort tells it to screen readers.
 */
@Component({
  selector: 'th[appSortHeader]',
  templateUrl: './sort-header.component.html',
  styleUrl: './sort-header.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { '[attr.aria-sort]': 'ariaSort()' },
})
export class SortHeaderComponent<C extends string> {
  readonly column = input.required<C>({ alias: 'appSortHeader' });
  readonly sort = input.required<TableSort<C>>();

  protected readonly active = computed(() => this.sort().column() === this.column());
  protected readonly ascending = computed(() => this.sort().direction() === 'asc');
  protected readonly ariaSort = computed(() =>
    this.active() ? (this.ascending() ? 'ascending' : 'descending') : 'none'
  );

  protected toggle(): void {
    this.sort().toggle(this.column());
  }
}
