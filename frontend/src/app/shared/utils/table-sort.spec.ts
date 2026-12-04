import { TableSort, compareSortValues, matchesSearch } from './table-sort';

interface Row {
  name: string;
  ttl: number | null;
}

const ROWS: Row[] = [
  { name: 'b10', ttl: 300 },
  { name: 'B2', ttl: null },
  { name: 'a', ttl: 60 },
];

describe('TableSort', () => {
  beforeEach(() => localStorage.clear());

  it('sorts by the column, reverses on a second click, and keeps empty values last', () => {
    const sort = new TableSort('spec', ['name', 'ttl'], { column: 'name', direction: 'asc' });
    const accessors = { name: (r: Row) => r.name, ttl: (r: Row) => r.ttl };
    // Text ignores case and compares numbers inside it by value.
    expect(sort.sortRows(ROWS, accessors).map(r => r.name)).toEqual(['a', 'B2', 'b10']);

    sort.toggle('ttl');
    expect(sort.sortRows(ROWS, accessors).map(r => r.ttl)).toEqual([60, 300, null]);
    sort.toggle('ttl');
    expect(sort.direction()).toBe('desc');
    expect(compareSortValues(null, 1)).toBeGreaterThan(0);
  });

  it('remembers the sort of the table, and ignores a stored column it does not have', () => {
    new TableSort('spec', ['name', 'ttl'], { column: 'name', direction: 'asc' }).toggle('ttl');
    const restored = new TableSort('spec', ['name', 'ttl'], { column: 'name', direction: 'asc' });
    expect([restored.column(), restored.direction()]).toEqual(['ttl', 'asc']);

    localStorage.setItem('table-sort:spec', JSON.stringify({ column: 'evil', direction: 'asc' }));
    const fallback = new TableSort('spec', ['name', 'ttl'], { column: 'name', direction: 'desc' });
    expect([fallback.column(), fallback.direction()]).toEqual(['name', 'desc']);
  });

  it('matches the search text in any value, case ignored', () => {
    expect(matchesSearch('  ', ['x'])).toBe(true);
    expect(matchesSearch('EXA', [null, 'www.example.com'])).toBe(true);
    expect(matchesSearch('zzz', ['example', 42, undefined])).toBe(false);
  });
});
