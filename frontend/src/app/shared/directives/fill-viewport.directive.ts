import {
  afterEveryRender,
  Directive,
  DOCUMENT,
  ElementRef,
  inject,
  input,
  signal,
} from '@angular/core';

/** Below this height, the element no longer shrinks: the page scrolls instead. */
const MIN_HEIGHT = 320;

/**
 * Lets a scrolling element (a `.table-responsive`) use the height left in the window.
 *
 * Its `max-height` goes from its top down to the bottom of the window, less `reserve`
 * pixels for what follows it (the page padding, a pagination). It is measured again after
 * each render and when the window is resized.
 */
@Directive({
  selector: '[appFillViewport]',
  host: {
    '[style.max-height.px]': 'maxHeight()',
    '(window:resize)': 'measure()',
  },
})
export class FillViewportDirective {
  private readonly element = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly window = inject(DOCUMENT).defaultView;

  /** Pixels kept free under the element, in the window. */
  readonly reserve = input(24, { alias: 'appFillViewport', transform: toReserve });

  protected readonly maxHeight = signal<number | null>(null);

  constructor() {
    afterEveryRender({ read: () => this.measure() });
  }

  protected measure(): void {
    if (!this.window) return;
    const top = this.element.nativeElement.getBoundingClientRect().top + this.window.scrollY;
    const height = Math.round(this.window.innerHeight - top - this.reserve());
    const next = Math.max(MIN_HEIGHT, height);
    if (next !== this.maxHeight()) this.maxHeight.set(next);
  }
}

/** `appFillViewport` alone keeps the default; `appFillViewport="72"` reserves 72 pixels. */
function toReserve(value: number | string | undefined): number {
  const reserve = Number(value);
  return value === '' || value === undefined || Number.isNaN(reserve) ? 24 : reserve;
}
