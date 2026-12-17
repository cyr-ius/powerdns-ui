import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { FillViewportDirective } from './fill-viewport.directive';

@Component({
  imports: [FillViewportDirective],
  // A test host: the template only exercises the directive.
  template: `
    <div style="height: 100px"></div>
    <div data-testid="default" appFillViewport></div>
    <div data-testid="reserve" appFillViewport="100"></div>
  `,
})
class HostComponent {}

async function setup(windowHeight: number) {
  Object.defineProperty(window, 'innerHeight', { configurable: true, value: windowHeight });
  const fixture = TestBed.createComponent(HostComponent);
  await fixture.whenStable();
  const el = fixture.nativeElement as HTMLElement;
  const maxHeight = (id: string) =>
    (el.querySelector(`[data-testid="${id}"]`) as HTMLElement).style.maxHeight;
  const top = (id: string) =>
    (el.querySelector(`[data-testid="${id}"]`) as HTMLElement).getBoundingClientRect().top;
  return { maxHeight, top };
}

describe('FillViewportDirective', () => {
  it('fills the window below the element, less the reserve', async () => {
    const { maxHeight, top } = await setup(2000);
    expect(maxHeight('default')).toBe(`${Math.round(2000 - top('default') - 24)}px`);
    expect(maxHeight('reserve')).toBe(`${Math.round(2000 - top('reserve') - 100)}px`);
  });

  it('never goes below a usable height', async () => {
    const { maxHeight } = await setup(200);
    expect(maxHeight('default')).toBe('320px');
  });
});
