import { computed, signal } from '@angular/core';

export type SortDirection = 'asc' | 'desc';

export interface SortState<C extends string> {
  readonly column: C;
  readonly direction: SortDirection;
}

/** A value a column is sorted by; empty values come last. */
export type SortValue = string | number | boolean | null | undefined;

/** How to read the sort value of each column of a row. */
export type SortAccessors<T, C extends string> = Readonly<Record<C, (row: T) => SortValue>>;

const STORAGE_PREFIX = 'table-sort:';
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });

/** Compare two sort values: numbers by value, text by locale (case ignored), empty last. */
export function compareSortValues(a: SortValue, b: SortValue): number {
  const aEmpty = a === null || a === undefined || a === '';
  const bEmpty = b === null || b === undefined || b === '';
  if (aEmpty || bEmpty) return aEmpty === bEmpty ? 0 : aEmpty ? 1 : -1;
  if (typeof a === 'number' && typeof b === 'number') return a - b;
  if (typeof a === 'boolean' && typeof b === 'boolean') return Number(a) - Number(b);
  return collator.compare(String(a), String(b));
}

/**
 * The sorted column of a table and its direction.
 *
 * Clicking a column sorts by it in ascending order, clicking it again reverses
 * the order. The choice is remembered in the browser under the table's key, so
 * a table opens sorted as the user left it.
 */
export class TableSort<const C extends string> {
  private readonly state;
  readonly column = computed(() => this.state().column);
  readonly direction = computed(() => this.state().direction);

  constructor(
    private readonly storageKey: string,
    private readonly columns: readonly C[],
    initial: SortState<C>
  ) {
    this.state = signal<SortState<C>>(this.restore() ?? initial);
  }

  /** Sort by the column, or reverse the order when it is already the sorted one. */
  toggle(column: C): void {
    const current = this.state();
    const direction: SortDirection =
      current.column === column && current.direction === 'asc' ? 'desc' : 'asc';
    this.state.set({ column, direction });
    try {
      localStorage.setItem(STORAGE_PREFIX + this.storageKey, JSON.stringify(this.state()));
    } catch {
      // Storage full or disabled: the sort still applies, it is just not remembered.
    }
  }

  /** Return a sorted copy of the rows; rows of equal value keep their order. */
  sortRows<T>(rows: readonly T[], accessors: SortAccessors<T, C>): T[] {
    const read = accessors[this.column()];
    const sign = this.direction() === 'asc' ? 1 : -1;
    return [...rows].sort((a, b) => compareSortValues(read(a), read(b)) * sign);
  }

  private restore(): SortState<C> | null {
    try {
      const raw = localStorage.getItem(STORAGE_PREFIX + this.storageKey);
      if (!raw) return null;
      const parsed: unknown = JSON.parse(raw);
      if (typeof parsed !== 'object' || parsed === null) return null;
      const { column, direction } = parsed as Record<string, unknown>;
      const known = this.columns.find(c => c === column);
      if (known === undefined || (direction !== 'asc' && direction !== 'desc')) return null;
      return { column: known, direction };
    } catch {
      return null;
    }
  }
}

/** Tell whether one of the values contains the search text, case ignored. */
export function matchesSearch(search: string, values: readonly SortValue[]): boolean {
  const needle = search.trim().toLowerCase();
  if (!needle) return true;
  return values.some(
    v => v !== null && v !== undefined && String(v).toLowerCase().includes(needle)
  );
}
