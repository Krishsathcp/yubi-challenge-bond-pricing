import { describe, expect, it } from 'vitest';
import type { CashFlow, ScenarioResult } from '../api/types';
import { cashFlowsToCsv, scenariosToCsv } from './exportData';

describe('cash-flow export', () => {
  const flow: CashFlow = {
    bond_id: 'B1', currency: 'USD', flow_type: 'COUPON', amount: '52.5000',
    contractual_date: '2026-12-15', payment_date: '2026-12-15',
    period: {
      sequence: 1, accrual_start: '2026-06-15', accrual_end: '2026-12-15', payment_date: '2026-12-15',
      reference_periods: [], frequency: 'SEMIANNUAL', year_fraction: '0.5', stub: 'NONE', payment_calendar_id: 'SYNTH_USD',
    },
    coupon_rate: '0.0525', reference_rate: null, spread: null, rate_provenance: null, projection_curve_id: null,
  };

  it('exports raw decimal strings and units, empty for unavailable', () => {
    const csv = cashFlowsToCsv([flow]);
    expect(csv).toContain('52.5000');
    expect(csv).toContain('0.5');
    expect(csv).toContain('0.0525');
    expect(csv).toContain('USD');
    // unavailable provenance -> empty, not zero
    const line = csv.split('\r\n')[1] ?? '';
    expect(line).not.toContain(',0,');
  });
});

describe('scenario export', () => {
  const scenario: ScenarioResult = {
    shock_bps: '100', shock_type: 'YIELD', base_dirty: '100',
    dirty_price: '99', clean_price: '99', monetary_change: '-1', percentage_change: '-1',
    duration_price: null, duration_convexity_price: null, approximation_error: null, error: null,
  };
  it('empty for unavailable metrics', () => {
    const csv = scenariosToCsv([scenario], 'YIELD');
    const header = csv.split('\r\n')[0] ?? '';
    const line = csv.split('\r\n')[1] ?? '';
    const durationIdx = header.split(',').indexOf('duration_price');
    expect(line.split(',')[durationIdx]).toBe('');
  });
});
