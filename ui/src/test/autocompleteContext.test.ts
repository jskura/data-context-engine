import { describe, it, expect } from 'vitest';
import {
  detectAutocompleteContext,
  extractPartialInput,
  extractReferencedTables,
} from '../lib/autocompleteContext.ts';

// ---------------------------------------------------------------------------
// extractReferencedTables
// ---------------------------------------------------------------------------

describe('extractReferencedTables', () => {
  it('extracts a single FROM table', () => {
    const tables = extractReferencedTables('SELECT * FROM users');
    expect(tables).toEqual([{ name: 'users' }]);
  });

  it('extracts table with alias', () => {
    const tables = extractReferencedTables('SELECT u.name FROM users u');
    expect(tables).toEqual([{ name: 'users', alias: 'u' }]);
  });

  it('extracts table with AS alias', () => {
    const tables = extractReferencedTables('SELECT u.name FROM users AS u');
    expect(tables).toEqual([{ name: 'users', alias: 'u' }]);
  });

  it('extracts multiple tables from JOIN', () => {
    const sql = 'SELECT * FROM orders o JOIN customers c ON o.cid = c.id';
    const tables = extractReferencedTables(sql);
    expect(tables).toHaveLength(2);
    expect(tables[0]).toEqual({ name: 'orders', alias: 'o' });
    expect(tables[1]).toEqual({ name: 'customers', alias: 'c' });
  });

  it('skips SQL keywords mistaken as aliases', () => {
    const sql = 'SELECT * FROM orders WHERE id = 1';
    const tables = extractReferencedTables(sql);
    expect(tables).toEqual([{ name: 'orders' }]);
  });

  it('handles LEFT JOIN', () => {
    const sql = 'SELECT * FROM a LEFT JOIN b ON a.id = b.id';
    const tables = extractReferencedTables(sql);
    expect(tables).toHaveLength(2);
    expect(tables[0].name).toBe('a');
    expect(tables[1].name).toBe('b');
  });

  it('returns empty for SQL without FROM', () => {
    expect(extractReferencedTables('SELECT 1')).toEqual([]);
  });
});

// ---------------------------------------------------------------------------
// detectAutocompleteContext — table mode
// ---------------------------------------------------------------------------

describe('detectAutocompleteContext — table mode', () => {
  it('triggers after FROM keyword', () => {
    const sql = 'SELECT * FROM ';
    const mode = detectAutocompleteContext(sql, sql.length);
    expect(mode.type).toBe('table');
  });

  it('triggers after FROM with partial text', () => {
    const sql = 'SELECT * FROM fct_';
    const mode = detectAutocompleteContext(sql, sql.length);
    expect(mode.type).toBe('table');
  });

  it('triggers after JOIN keyword', () => {
    const sql = 'SELECT * FROM a JOIN ';
    const mode = detectAutocompleteContext(sql, sql.length);
    expect(mode.type).toBe('table');
  });
});

// ---------------------------------------------------------------------------
// detectAutocompleteContext — column mode (dot-trigger)
// ---------------------------------------------------------------------------

describe('detectAutocompleteContext — column mode', () => {
  it('triggers after alias dot', () => {
    const sql = 'SELECT u.';
    const mode = detectAutocompleteContext(sql, sql.length);
    expect(mode).toEqual({ type: 'column', table: 'u' });
  });

  it('triggers after alias dot with partial column', () => {
    const sql = 'SELECT u.na';
    const mode = detectAutocompleteContext(sql, sql.length);
    expect(mode).toEqual({ type: 'column', table: 'u' });
  });

  it('triggers after table dot in WHERE', () => {
    const sql = 'SELECT * FROM users WHERE users.';
    const mode = detectAutocompleteContext(sql, sql.length);
    expect(mode).toEqual({ type: 'column', table: 'users' });
  });
});

// ---------------------------------------------------------------------------
// detectAutocompleteContext — select_column mode
// ---------------------------------------------------------------------------

describe('detectAutocompleteContext — select_column mode', () => {
  it('triggers in SELECT clause when tables are in FROM', () => {
    const sql = 'SELECT na\nFROM users';
    // Cursor is at position 9 (after "na")
    const mode = detectAutocompleteContext(sql, 9);
    expect(mode.type).toBe('select_column');
    if (mode.type === 'select_column') {
      expect(mode.tables).toEqual(['users']);
    }
  });

  it('does not trigger in SELECT without FROM in full SQL', () => {
    const sql = 'SELECT na';
    const mode = detectAutocompleteContext(sql, sql.length);
    // No FROM in the SQL at all, so no tables to suggest from
    expect(mode.type).toBe('none');
  });

  it('triggers after comma in SELECT clause', () => {
    // "SELECT id, na" — cursor at 14 means after the newline char, which is after "na"
    // The regex looks for (?:,\s*|\bSELECT\s+)(\w+)$ — "SELECT id, na" ends with ", na"
    const sql = 'SELECT id, na\nFROM users';
    // Cursor at 13 = end of "na" before newline
    const mode = detectAutocompleteContext(sql, 13);
    expect(mode.type).toBe('select_column');
  });
});

// ---------------------------------------------------------------------------
// detectAutocompleteContext — none
// ---------------------------------------------------------------------------

describe('detectAutocompleteContext — none', () => {
  it('returns none for empty string', () => {
    expect(detectAutocompleteContext('', 0).type).toBe('none');
  });

  it('returns none when cursor is after WHERE with no trigger', () => {
    const sql = 'SELECT * FROM users WHERE ';
    const mode = detectAutocompleteContext(sql, sql.length);
    expect(mode.type).toBe('none');
  });

  it('returns none in GROUP BY clause', () => {
    const sql = 'SELECT * FROM users GROUP BY ';
    const mode = detectAutocompleteContext(sql, sql.length);
    expect(mode.type).toBe('none');
  });
});

// ---------------------------------------------------------------------------
// extractPartialInput
// ---------------------------------------------------------------------------

describe('extractPartialInput', () => {
  it('extracts partial after FROM', () => {
    const sql = 'SELECT * FROM fct_ord';
    expect(extractPartialInput(sql, sql.length)).toBe('fct_ord');
  });

  it('extracts partial after dot', () => {
    const sql = 'SELECT u.na';
    expect(extractPartialInput(sql, sql.length)).toBe('na');
  });

  it('returns empty string at space', () => {
    const sql = 'SELECT * FROM ';
    expect(extractPartialInput(sql, sql.length)).toBe('');
  });

  it('handles empty SQL', () => {
    expect(extractPartialInput('', 0)).toBe('');
  });

  it('extracts from middle of SQL', () => {
    const sql = 'SELECT abc, def FROM users';
    // Cursor at position 10 (after "abc")
    expect(extractPartialInput(sql, 10)).toBe('abc');
  });
});
