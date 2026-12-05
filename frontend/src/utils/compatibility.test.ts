import { describe, expect, it } from 'vitest';
import { compareDecimals, decimalIssue, decimalSign, manualProvenanceAllowed, yieldIssue } from './compatibility';

describe('form compatibility', () => {
  it('checks decimal signs without binary floating-point underflow or expansion', () => {
    expect(decimalSign('1.3e-100000')).toBe(1);
    expect(decimalSign('-0E+100000')).toBe(0);
    expect(decimalSign('-3e-700')).toBe(-1);
    expect(decimalSign('Infinity')).toBeNull();
    expect(decimalIssue('-0', 'Face value', 'positive')).toMatch(/positive/);
  });

  it('compares scale-equivalent prices and very precise rate bounds', () => {
    expect(compareDecimals('1.2300e2', '123')).toBe(0);
    expect(compareDecimals('1e-9000000', '0')).toBeGreaterThan(0);
    expect(compareDecimals('-2.0000000000000000001', '-2')).toBeLessThan(0);
    expect(yieldIssue('ACT/365F', 'PERIODIC', '2', '-2')).toMatch(/greater/);
    expect(yieldIssue('ACT/365F', 'PERIODIC', '2', '-1.9999999999999999999')).toBeNull();
  });

  it('reserves ICMA for contractual accrual and checks only periodic frequencies', () => {
    expect(yieldIssue('ACT/ACT ICMA', 'PERIODIC', '2')).toMatch(/contractual/);
    expect(yieldIssue('ACT/365F', 'PERIODIC', '1.5')).toMatch(/whole/);
    expect(yieldIssue('ACT/365F', 'CONTINUOUS', '', '-0.015')).toBeNull();
  });

  it('limits manual constant models to assumed or synthetic provenance', () => {
    expect(['observed', 'simulated', 'assumed', 'synthetic'].filter(manualProvenanceAllowed))
      .toEqual(['assumed', 'synthetic']);
  });
});
