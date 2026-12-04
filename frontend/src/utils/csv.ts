/** RFC-4180-style CSV generation. Unavailable values are empty, never zero. */

export type CsvValue = string | number | null | undefined;

/** Escape a single CSV field. */
export function csvEscape(value: CsvValue): string {
  if (value === null || value === undefined) return '';
  const s = typeof value === 'number' ? String(value) : value;
  if (s.length === 0) return '';
  if (/[",\n\r]/.test(s) || s !== s.trim()) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

/** Build a CSV document. `undefined`/`null` become empty cells. */
export function buildCsv(headers: string[], rows: CsvValue[][]): string {
  const lines = [headers.map(csvEscape).join(','), ...rows.map((r) => r.map(csvEscape).join(','))];
  return lines.join('\r\n') + '\r\n';
}

/** Keep formula-like text inert in spreadsheet exports. Numeric columns stay verbatim. */
export function buildSpreadsheetCsv(headers: string[], rows: CsvValue[][], textColumns: string[]): string {
  const textIndices = new Set(textColumns.map((column) => headers.indexOf(column)));
  return buildCsv(headers, rows.map((row) => row.map((value, index) => {
    if (!textIndices.has(index) || typeof value !== 'string') return value;
    const leading = value.normalize('NFKC').replace(/^[\s\p{Cc}\p{Cf}]*/u, '');
    return /^[=+@-]/.test(leading) || /^[\t\r\n]/.test(value) ? `'${value}` : value;
  })));
}

/** Serialize rows of records to CSV; missing keys become empty cells. */
export function recordsToCsv(headers: string[], records: Array<Record<string, CsvValue>>): string {
  return buildCsv(
    headers,
    records.map((rec) => headers.map((h) => rec[h] ?? null)),
  );
}
