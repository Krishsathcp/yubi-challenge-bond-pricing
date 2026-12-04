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

/** Serialize rows of records to CSV; missing keys become empty cells. */
export function recordsToCsv(headers: string[], records: Array<Record<string, CsvValue>>): string {
  return buildCsv(
    headers,
    records.map((rec) => headers.map((h) => rec[h] ?? null)),
  );
}
