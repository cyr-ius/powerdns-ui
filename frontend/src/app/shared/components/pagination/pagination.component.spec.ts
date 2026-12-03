import { TestBed } from '@angular/core/testing';
import { provideTranslateService } from '@ngx-translate/core';
import { PaginationComponent } from './pagination.component';

function setup(total: number, page: number) {
  TestBed.configureTestingModule({
    imports: [PaginationComponent],
    providers: [provideTranslateService({ lang: 'en' })],
  });
  const fixture = TestBed.createComponent(PaginationComponent);
  fixture.componentRef.setInput('total', total);
  fixture.componentRef.setInput('pageSize', 50);
  fixture.componentRef.setInput('page', page);
  fixture.detectChanges();
  const el = fixture.nativeElement as HTMLElement;
  const button = (id: string) =>
    el.querySelector(`[data-testid="pagination-${id}"]`) as HTMLButtonElement | null;
  return { fixture, el, button };
}

describe('PaginationComponent', () => {
  it('is hidden when every item fits on one page', () => {
    const { button } = setup(50, 0);
    expect(button('next')).toBeNull();
  });

  it('moves to the next page and stops at the last one', () => {
    const { fixture, button } = setup(120, 0);
    expect(button('previous')!.disabled).toBe(true);

    button('next')!.click();
    fixture.detectChanges();
    button('next')!.click();
    fixture.detectChanges();

    expect(fixture.componentInstance.page()).toBe(2);
    expect(button('next')!.disabled).toBe(true);
    expect(button('previous')!.disabled).toBe(false);
  });

  it('goes back to the previous page', () => {
    const { fixture, button } = setup(120, 1);
    button('previous')!.click();
    expect(fixture.componentInstance.page()).toBe(0);
  });
});
