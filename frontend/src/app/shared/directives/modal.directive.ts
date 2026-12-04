import {
  afterNextRender,
  DestroyRef,
  Directive,
  DOCUMENT,
  ElementRef,
  inject,
  output,
} from '@angular/core';

const FOCUSABLE = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled]):not([type="hidden"])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[tabindex]:not([tabindex="-1"])',
].join(',');

let nextTitleId = 0;

/**
 * Makes a Bootstrap modal (`<div class="modal d-block">`) accessible from the keyboard.
 *
 * - `role="dialog"`, `aria-modal`, and the `.modal-title` as its accessible name;
 * - focus moves into the modal when it opens (the first field, else the first control),
 *   stays inside it with Tab, and goes back to where it was when the modal closes;
 * - Escape emits `dismiss`. A modal that must not be dismissed (a secret shown once,
 *   an expired session) simply does not listen to it.
 */
@Directive({
  selector: '[appModal]',
  host: {
    role: 'dialog',
    'aria-modal': 'true',
    '(keydown.escape)': 'onEscape($event)',
    '(keydown.tab)': 'keepFocusInside($event, false)',
    '(keydown.shift.tab)': 'keepFocusInside($event, true)',
  },
})
export class ModalDirective {
  readonly dismiss = output<void>();

  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
  private readonly opener = inject(DOCUMENT).activeElement;

  constructor() {
    afterNextRender(() => {
      this.labelWithTitle();
      const field = this.host.querySelector<HTMLElement>(
        '.modal-body input:not([disabled]), .modal-body select, .modal-body textarea'
      );
      (field ?? this.focusable()[0] ?? this.host).focus();
    });
    inject(DestroyRef).onDestroy(() => {
      if (this.opener instanceof HTMLElement && this.opener.isConnected) {
        this.opener.focus();
      }
    });
  }

  protected onEscape(event: Event): void {
    event.preventDefault();
    this.dismiss.emit();
  }

  protected keepFocusInside(event: Event, backwards: boolean): void {
    const controls = this.focusable();
    if (controls.length === 0) {
      event.preventDefault();
      return;
    }
    const first = controls[0];
    const last = controls[controls.length - 1];
    const active = this.host.ownerDocument.activeElement;
    if (backwards && (active === first || active === this.host)) {
      event.preventDefault();
      last.focus();
    } else if (!backwards && active === last) {
      event.preventDefault();
      first.focus();
    }
  }

  private focusable(): HTMLElement[] {
    return Array.from(this.host.querySelectorAll<HTMLElement>(FOCUSABLE));
  }

  private labelWithTitle(): void {
    const title = this.host.querySelector<HTMLElement>('.modal-title');
    if (!title || this.host.hasAttribute('aria-labelledby')) return;
    title.id ||= `app-modal-title-${nextTitleId++}`;
    this.host.setAttribute('aria-labelledby', title.id);
  }
}
