import { TestBed } from '@angular/core/testing';
import { provideTranslateService } from '@ngx-translate/core';
import { AuditService } from '../../../../core/services/audit.service';
import { PdnsLogEntry } from '../../../../shared/models/audit.model';
import { AuditPdnsLogsComponent } from './audit-pdns-logs.component';

/** `count` log lines, one second apart, every third one an error. */
function logs(count: number): PdnsLogEntry[] {
  return Array.from({ length: count }, (_, i) => ({
    raw: `line ${i}`,
    count: 1,
    timestamp: null,
    date: new Date(Date.UTC(2026, 0, 1, 0, 0, i)).toISOString(),
    prio: i % 3 === 0 ? 'Error' : 'Info',
    subsystem: 'receiver',
    message: `line ${i}`,
    fields: {},
  }));
}

async function setup(entries: PdnsLogEntry[]) {
  localStorage.removeItem('table-sort:audit-pdns-logs');
  TestBed.configureTestingModule({
    imports: [AuditPdnsLogsComponent],
    providers: [
      provideTranslateService({ lang: 'en' }),
      { provide: AuditService, useValue: { getPdnsLogs: async () => entries } },
    ],
  });
  const component = TestBed.createComponent(AuditPdnsLogsComponent).componentInstance;
  await component.ngOnInit();
  return component;
}

describe('AuditPdnsLogsComponent', () => {
  it('shows the logs by page, the newest first', async () => {
    const component = await setup(logs(250));
    expect(component.pageRows().length).toBe(100);
    expect(component.pageRows()[0].entry.raw).toBe('line 249');
    component.page.set(2);
    expect(component.pageRows().length).toBe(50);
    expect(component.pageRows()[49].entry.raw).toBe('line 0');
  });

  it('goes back to the first page when a filter changes', async () => {
    const component = await setup(logs(250));
    component.page.set(2);
    component.filterLevel.set('Error');
    expect(component.page()).toBe(0);
    expect(component.visibleRows().length).toBe(84);
    expect(component.pageRows().every(row => row.entry.prio === 'Error')).toBe(true);
  });
});
