import { ChangeDetectionStrategy, Component, input, model } from '@angular/core';

/** The search field of a table: filters its rows on the text typed. */
@Component({
  selector: 'app-table-search',
  templateUrl: './table-search.component.html',
  styleUrl: './table-search.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { class: 'd-block' },
})
export class TableSearchComponent {
  readonly value = model('');
  /** Placeholder, also the accessible label of the field. */
  readonly label = input.required<string>();

  protected onInput(event: Event): void {
    this.value.set((event.target as HTMLInputElement).value);
  }
}
