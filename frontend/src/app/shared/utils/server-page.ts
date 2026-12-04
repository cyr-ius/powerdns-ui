import { computed, DestroyRef, inject, linkedSignal, signal } from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { debounce, distinctUntilChanged, map, timer } from 'rxjs';
import { Page, PageQuery } from '../models/pdns.model';
import { TableSort } from './table-sort';

/** Items shown per page in the lists paginated by the server. */
export const DEFAULT_PAGE_SIZE = 50;
/** Delay after the last keystroke of a search before the list is reloaded. */
const SEARCH_DEBOUNCE_MS = 250;

export interface ServerPageOptions<K> {
  /** What the list depends on besides the page and the search, e.g. the selected catalog.
   *  null: there is nothing to load. A new value goes back to the first page. */
  readonly source?: () => K | null;
  readonly pageSize?: number;
  /** The search text, when a form of the screen holds it; else the search signal. */
  readonly search?: () => string;
  /** Called when a page cannot be loaded. */
  readonly onError?: () => void;
  /** The sorted column of the table, applied by the server to the whole list. */
  readonly sort?: TableSort<string>;
}

/**
 * The current page of a list paginated by the server (offset, limit and q).
 *
 * It reloads when the page or the source changes, and when the user stops
 * typing a search (which goes back to the first page). An answer that comes
 * after a newer request is ignored. Create it in an injection context, as a
 * field of a component.
 */
export class ServerPage<T, K = true> {
  readonly pageSize: number;
  /** The items of the current page. */
  readonly items = signal<T[]>([]);
  /** Number of items matching the search, all pages included. */
  readonly total = signal(0);
  readonly isLoading = signal(false);
  readonly search = signal('');

  private readonly searchSource: () => string;
  private readonly term = computed(() => this.searchSource().trim());
  private readonly key: () => K | null;
  private readonly sort?: TableSort<string>;
  private readonly sortState = computed(() =>
    this.sort ? `${this.sort.column()}:${this.sort.direction()}` : ''
  );
  /** Current page, counted from 0; back to 0 when the search, the sort or the source changes. */
  readonly page = linkedSignal<unknown[], number>({
    source: () => [this.term(), this.key(), this.sortState()],
    computation: () => 0,
  });

  private readonly onError?: () => void;
  /** Number of the last request sent. */
  private request = 0;

  constructor(
    private readonly fetch: (query: PageQuery, key: K) => Promise<Page<T>>,
    options: ServerPageOptions<K> = {}
  ) {
    this.pageSize = options.pageSize ?? DEFAULT_PAGE_SIZE;
    this.key = options.source ?? (() => true as K);
    this.searchSource = options.search ?? (() => this.search());
    this.onError = options.onError;
    this.sort = options.sort;

    // Read at the first emission only: the search may come from a field declared later.
    let lastTerm: string | undefined;
    toObservable(
      computed(() => ({
        q: this.term(),
        page: this.page(),
        key: this.key(),
        sort: this.sortState(),
      }))
    )
      .pipe(
        // Wait for the end of the typing; a page or a source change loads at once.
        debounce(state => {
          const typing = lastTerm !== undefined && state.q !== lastTerm;
          lastTerm = state.q;
          return timer(typing ? SEARCH_DEBOUNCE_MS : 0);
        }),
        map(state => JSON.stringify(state)),
        distinctUntilChanged(),
        takeUntilDestroyed(inject(DestroyRef))
      )
      .subscribe(() => void this.reload());
  }

  /** Load the current page again, e.g. after a change. */
  async reload(): Promise<void> {
    const request = ++this.request;
    const key = this.key();
    if (key === null) {
      this.items.set([]);
      this.total.set(0);
      return;
    }
    this.isLoading.set(true);
    try {
      const result = await this.fetch(
        {
          offset: this.page() * this.pageSize,
          limit: this.pageSize,
          q: this.term() || undefined,
          sort: this.sort?.column(),
          order: this.sort?.direction(),
        },
        key
      );
      if (request !== this.request) return;
      // The last item of the last page was removed: show the page before.
      if (result.items.length === 0 && this.page() > 0) {
        this.page.update(p => p - 1);
        return;
      }
      this.items.set(result.items);
      this.total.set(result.total);
    } catch {
      if (request === this.request) this.onError?.();
    } finally {
      if (request === this.request) this.isLoading.set(false);
    }
  }
}
