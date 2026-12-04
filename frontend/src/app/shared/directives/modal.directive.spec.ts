import { Component, signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { ModalDirective } from './modal.directive';

@Component({
  imports: [ModalDirective],
  // A test host: the template only exercises the directive.
  template: `
    <button type="button" data-testid="opener">Open</button>
    @if (open()) {
      <div class="modal d-block" tabindex="-1" appModal (dismiss)="dismissed = dismissed + 1">
        <h5 class="modal-title">Title</h5>
        <button type="button" class="btn-close" data-testid="close"></button>
        <div class="modal-body"><input data-testid="field" /></div>
        <button type="button" data-testid="save">Save</button>
      </div>
    }
  `,
})
class HostComponent {
  readonly open = signal(false);
  dismissed = 0;
}

function setup() {
  const fixture = TestBed.createComponent(HostComponent);
  document.body.appendChild(fixture.nativeElement);
  fixture.detectChanges();
  const el = fixture.nativeElement as HTMLElement;
  const byId = (id: string) => el.querySelector<HTMLElement>(`[data-testid="${id}"]`);
  const modal = () => el.querySelector<HTMLElement>('[appModal]');
  const press = (key: string, shiftKey = false) =>
    document.activeElement!.dispatchEvent(
      new KeyboardEvent('keydown', { key, shiftKey, bubbles: true, cancelable: true })
    );
  byId('opener')!.focus();
  fixture.componentInstance.open.set(true);
  fixture.detectChanges();
  TestBed.tick();
  return { fixture, byId, modal, press };
}

describe('ModalDirective', () => {
  it('is a dialog named by its title, with the focus on its first field', () => {
    const { byId, modal } = setup();

    expect(modal()!.getAttribute('role')).toBe('dialog');
    expect(modal()!.getAttribute('aria-modal')).toBe('true');
    const titleId = modal()!.getAttribute('aria-labelledby')!;
    expect(document.getElementById(titleId)!.textContent).toBe('Title');
    expect(document.activeElement).toBe(byId('field'));
  });

  it('asks to be dismissed on Escape and gives the focus back when closed', () => {
    const { fixture, byId, press } = setup();

    press('Escape');
    expect(fixture.componentInstance.dismissed).toBe(1);

    fixture.componentInstance.open.set(false);
    fixture.detectChanges();
    expect(document.activeElement).toBe(byId('opener'));
  });

  it('keeps the focus inside the modal with Tab', () => {
    const { byId, press } = setup();

    byId('save')!.focus();
    press('Tab');
    expect(document.activeElement).toBe(byId('close'));

    press('Tab', true);
    expect(document.activeElement).toBe(byId('save'));
  });
});
