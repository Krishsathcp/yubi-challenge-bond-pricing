import { describe, expect, it } from 'vitest';
import { buildCsv, buildSpreadsheetCsv, csvEscape, recordsToCsv } from './csv';

describe('CSV escaping', () => {
  it('neutralizes formula-like text while preserving signed Decimal fields', () => {
    const price = '-1.2345678901234567890123456789';
    const text = ['=1+2', '  +4', '-123', '\t@X', '\u200b＝1', '\nlabel'];
    for (const term of text) {
      expect(buildSpreadsheetCsv(['bond_id', 'price'], [[term, price]], ['bond_id']))
        .toBe(buildCsv(['bond_id', 'price'], [[`'${term}`, price]]));
    }
    expect(buildSpreadsheetCsv(['bond_id', 'price'], [['normal-id', price]], ['bond_id']))
      .toBe(`bond_id,price\r\nnormal-id,${price}\r\n`);
  });

  it('escapes commas, quotes, newlines', () => {
    expect(csvEscape('a,b')).toBe('"a,b"');
    expect(csvEscape('a"b')).toBe('"a""b"');
    expect(csvEscape('a\nb')).toBe('"a\nb"');
    expect(csvEscape('a\r\nb')).toBe('"a\r\nb"');
  });

  it('leaves plain values unquoted', () => {
    expect(csvEscape('1000.00')).toBe('1000.00');
    expect(csvEscape('SYNTH-USD-FIXED-ANNUAL-01')).toBe('SYNTH-USD-FIXED-ANNUAL-01');
  });

  it('unavailable values become empty, never zero', () => {
    expect(csvEscape(null)).toBe('');
    expect(csvEscape(undefined)).toBe('');
  });

  it('preserves Decimal strings verbatim', () => {
    expect(csvEscape('933.2457951387130482381593527')).toBe('933.2457951387130482381593527');
    expect(csvEscape('0E+4')).toBe('0E+4');
  });

  it('builds CSV with header', () => {
    const csv = buildCsv(['a', 'b'], [['1', null], ['x,y', 'z"z']]);
    expect(csv).toBe('a,b\r\n1,\r\n"x,y","z""z"\r\n');
  });

  it('recordsToCsv maps missing keys to empty', () => {
    const csv = recordsToCsv(['a', 'b'], [{ a: '1' }]);
    expect(csv).toBe('a,b\r\n1,\r\n');
  });
});
