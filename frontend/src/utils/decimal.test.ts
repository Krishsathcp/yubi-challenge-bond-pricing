import { describe, expect, it } from 'vitest';
import {
  decimalToPlainString,
  formatDecimalDisplay,
  formatRateAsPercent,
  isValidDecimalString,
  isZeroDecimalString,
  multiplyDecimalStringByPowerOfTen,
  normalizeDecimalString,
  toChartNumber,
} from './decimal';

describe('decimal string preservation', () => {
  it('accepts backend exponent-notation zeros', () => {
    expect(isValidDecimalString('0E+4')).toBe(true);
    expect(isValidDecimalString('0E-24')).toBe(true);
    expect(isValidDecimalString('-1.0571335E-18')).toBe(true);
    expect(isZeroDecimalString('0E+4')).toBe(true);
    expect(isZeroDecimalString('0E-24')).toBe(true);
  });

  it('rejects non-decimal strings', () => {
    expect(isValidDecimalString('')).toBe(false);
    expect(isValidDecimalString('abc')).toBe(false);
    expect(isValidDecimalString('NaN')).toBe(false);
    expect(isValidDecimalString('Infinity')).toBe(false);
    expect(isValidDecimalString('1,000')).toBe(false);
  });

  it('expands exponent notation exactly without Number', () => {
    expect(decimalToPlainString('0E+4')).toBe('0');
    expect(decimalToPlainString('1.05E+2')).toBe('105');
    expect(decimalToPlainString('1.0571335E-3')).toBe('0.0010571335');
    expect(decimalToPlainString('-1.0571335E-18')).toBe('-0.0000000000000000010571335');
    expect(decimalToPlainString('1000.00')).toBe('1000.00');
  });

  it('does not lose precision on long Decimal strings', () => {
    const raw = '933.2457951387130482381593527';
    expect(decimalToPlainString(raw)).toBe(raw);
    // A JS number would round; our string path must not.
    expect(String(Number(raw))).not.toBe(raw);
    expect(formatDecimalDisplay(raw, 6)).toBe('933.245795');
  });

  it('normalizes trailing zeros and -0', () => {
    expect(normalizeDecimalString('1.500')).toBe('1.5');
    expect(normalizeDecimalString('-0')).toBe('0');
    expect(normalizeDecimalString('0E+4')).toBe('0');
  });

  it('half-up display rounding is string-only', () => {
    expect(formatDecimalDisplay('0.0000005', 6)).toBe('0.000001');
    expect(formatDecimalDisplay('0.0000004', 6)).toBe('0');
    expect(formatDecimalDisplay('2.675', 2)).toBe('2.68'); // no binary-float artifact
    expect(formatDecimalDisplay('1.005', 2)).toBe('1.01');
  });

  it('formats annual decimal rate as percent', () => {
    expect(formatRateAsPercent('0.0525')).toBe('5.25%');
    expect(formatRateAsPercent('0.005')).toBe('0.5%');
    expect(formatRateAsPercent(null)).toBe('—');
  });

  it('multiplies by powers of ten with string math', () => {
    expect(multiplyDecimalStringByPowerOfTen('0.0525', 2)).toBe('5.25');
    expect(multiplyDecimalStringByPowerOfTen('0.000001', 6)).toBe('1');
  });

  it('toChartNumber returns null for unavailable (not zero)', () => {
    expect(toChartNumber(null)).toBeNull();
    expect(toChartNumber(undefined)).toBeNull();
    expect(toChartNumber('abc')).toBeNull();
    expect(toChartNumber('0')).toBe(0);
    expect(toChartNumber('0E+4')).toBe(0);
  });
});
