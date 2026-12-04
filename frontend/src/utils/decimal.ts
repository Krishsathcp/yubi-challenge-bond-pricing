/**
 * Decimal-string utilities.
 *
 * Authoritative financial values arrive as decimal strings. These helpers
 * perform string-only inspection; they NEVER parse through JavaScript Number
 * for anything that will be submitted to the backend. `toChartNumber` exists
 * solely for pixel-level chart visualization.
 */

/** Accepts plain decimals and exponent notation ("0E+4", "-1.0571335E-18"). */
const DECIMAL_RE = /^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$/;

export function isValidDecimalString(value: string): boolean {
  if (typeof value !== 'string') return false;
  const trimmed = value.trim();
  if (trimmed.length === 0) return false;
  return DECIMAL_RE.test(trimmed);
}

/** True when the decimal string represents zero in any form. */
export function isZeroDecimalString(value: string): boolean {
  if (!isValidDecimalString(value)) return false;
  const plain = decimalToPlainString(value);
  return /^[+-]?0+(\.0+)?$/.test(plain);
}

/**
 * Expand exponent notation to a plain decimal string without Number().
 * Preserves the exact value; no rounding is performed.
 */
export function decimalToPlainString(value: string): string {
  const trimmed = value.trim();
  if (!DECIMAL_RE.test(trimmed)) return trimmed;
  const match = /^([+-]?)(\d+)?(?:\.(\d*))?(?:[eE]([+-]?\d+))?$/.exec(trimmed);
  if (!match) return trimmed;
  const sign = match[1] === '-' ? '-' : '';
  const intPart = match[2] ?? '';
  const fracPart = match[3] ?? '';
  const exp = match[4] ? parseInt(match[4], 10) : 0;
  let digits = intPart + fracPart;
  let pointIndex = intPart.length + exp; // where '.' should sit within digits
  // Strip leading zeros in digits, adjusting pointIndex.
  let leadingStripped = 0;
  while (digits.length > 0 && digits[0] === '0') {
    digits = digits.slice(1);
    leadingStripped += 1;
  }
  pointIndex -= leadingStripped;
  if (digits.length === 0) return `${sign}0`;
  let out: string;
  if (pointIndex <= 0) {
    out = `0.${'0'.repeat(-pointIndex)}${digits}`;
  } else if (pointIndex >= digits.length) {
    out = digits + '0'.repeat(pointIndex - digits.length);
  } else {
    out = `${digits.slice(0, pointIndex)}.${digits.slice(pointIndex)}`;
  }
  // Normalize a bare leading zero.
  if (out.startsWith('.')) out = `0${out}`;
  if (out.startsWith('-.')) out = `-0${out.slice(1)}`;
  return `${sign}${out}`;
}

/** Remove insignificant trailing zeros in the fractional part; normalize -0. */
export function normalizeDecimalString(value: string): string {
  if (!isValidDecimalString(value)) return value;
  let s = decimalToPlainString(value);
  if (s.includes('.')) {
    s = s.replace(/0+$/, '').replace(/\.$/, '');
  }
  if (isZeroDecimalString(s)) return '0';
  return s;
}

/**
 * Presentation-only formatting: cap the number of fraction digits with
 * HALF-UP string rounding. The untouched original remains available for
 * tables, tooltips and exports. Never use the result for submission.
 */
export function formatDecimalDisplay(value: string | null | undefined, maxFrac = 6): string {
  if (value === null || value === undefined) return '—';
  if (!isValidDecimalString(value)) return value;
  const plain = decimalToPlainString(value);
  const rounded = roundHalfUpString(plain, maxFrac);
  return rounded;
}

function roundHalfUpString(plain: string, maxFrac: number): string {
  const negative = plain.startsWith('-');
  const unsigned = negative ? plain.slice(1) : plain;
  const dot = unsigned.indexOf('.');
  const intPart = dot === -1 ? unsigned : unsigned.slice(0, dot);
  const fracPart = dot === -1 ? '' : unsigned.slice(dot + 1);
  if (fracPart.length <= maxFrac) {
    const trimmed = intPart + (fracPart.length > 0 ? `.${fracPart}` : '');
    return normalizeDecimalString((negative ? '-' : '') + trimmed);
  }
  const keep = fracPart.slice(0, maxFrac);
  const rest = fracPart.slice(maxFrac);
  // Half-up on the digit after the kept region (no round-to-even).
  const roundUp = rest[0] !== undefined && rest[0] >= '5';
  let digits = (intPart + keep).split('');
  if (roundUp) {
    let i = digits.length - 1;
    for (; i >= 0; i--) {
      const ch = digits[i];
      if (ch === undefined) break;
      if (ch === '9') {
        digits[i] = '0';
      } else if (ch >= '0' && ch <= '8') {
        digits[i] = String.fromCharCode(ch.charCodeAt(0) + 1);
        break;
      } else {
        break;
      }
    }
    if (i < 0) digits = ['1', ...digits];
  }
  const digitStr = digits.join('');
  const intLen = intPart.length;
  const newInt = digitStr.slice(0, intLen) || '0';
  const newFrac = digitStr.slice(intLen);
  const body = newFrac.length > 0 ? `${newInt}.${newFrac}` : newInt;
  const result = normalizeDecimalString((negative ? '-' : '') + body);
  return result;
}

/** Format a percentage rate string as e.g. 5.25% without Number coercion. */
export function formatRateAsPercent(value: string | null | undefined, maxFrac = 4): string {
  if (value === null || value === undefined) return '—';
  if (!isValidDecimalString(value)) return value;
  const scaled = multiplyDecimalStringByPowerOfTen(decimalToPlainString(value), 2);
  return `${formatDecimalDisplay(scaled, maxFrac)}%`;
}

/** Multiply a plain decimal string by 10^n with pure string math. */
export function multiplyDecimalStringByPowerOfTen(plain: string, n: number): string {
  if (!isValidDecimalString(plain)) return plain;
  const s = decimalToPlainString(plain);
  const negative = s.startsWith('-');
  const unsigned = negative ? s.slice(1) : s;
  const dot = unsigned.indexOf('.');
  const intPart = dot === -1 ? unsigned : unsigned.slice(0, dot);
  const fracPart = dot === -1 ? '' : unsigned.slice(dot + 1);
  let digits = intPart + fracPart;
  let point = intPart.length + n;
  // strip leading zeros
  let strip = 0;
  while (digits.length > 0 && digits[0] === '0') {
    digits = digits.slice(1);
    strip += 1;
  }
  point -= strip;
  if (digits.length === 0) return '0';
  let out: string;
  if (point <= 0) out = `0.${'0'.repeat(-point)}${digits}`;
  else if (point >= digits.length) out = digits + '0'.repeat(point - digits.length);
  else out = `${digits.slice(0, point)}.${digits.slice(point)}`;
  const normalized = normalizeDecimalString((negative ? '-' : '') + out);
  return normalized;
}

/** Basis-point value as string with no Number coercion of the source. */
export function formatBps(value: string | null | undefined, maxFrac = 4): string {
  if (value === null || value === undefined) return '—';
  return `${formatDecimalDisplay(value, maxFrac)} bps`;
}

/**
 * Convert a decimal string to a JS number ONLY for chart pixels.
 * Returns null for unavailable/invalid values so charts can gap instead of
 * silently rendering zero. Never feed results back to the backend.
 */
export function toChartNumber(value: string | null | undefined): number | null {
  if (value === null || value === undefined) return null;
  if (!isValidDecimalString(value)) return null;
  const plain = decimalToPlainString(value);
  const n = Number(plain);
  return Number.isFinite(n) ? n : null;
}

/** Compact display for chart axes. Visualization only. */
export function formatChartTick(value: number): string {
  if (!Number.isFinite(value)) return '';
  const abs = Math.abs(value);
  if (abs >= 1e9) return `${(value / 1e9).toFixed(1)}B`;
  if (abs >= 1e6) return `${(value / 1e6).toFixed(1)}M`;
  if (abs >= 1e3) return `${(value / 1e3).toFixed(1)}k`;
  if (abs >= 1) return value.toFixed(2);
  return value.toPrecision(3);
}

/** Monetary display preserving raw precision; unit label applied by caller. */
export function formatMoney(value: string | null | undefined, maxFrac = 4): string {
  if (value === null || value === undefined) return '—';
  if (!isValidDecimalString(value)) return value;
  return formatDecimalDisplay(value, maxFrac);
}

/** Require quoted financial values in uploaded JSON before using parsed data. */
export function parseFinancialJson(text: string, decimalFields: readonly string[]): unknown {
  return JSON.parse(text, (key, value: unknown) => {
    if (decimalFields.includes(key) && value !== null &&
        (typeof value !== 'string' || !isValidDecimalString(value))) {
      throw new Error(`Use a quoted decimal string for ${key}.`);
    }
    return value;
  });
}
