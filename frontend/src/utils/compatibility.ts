import type { Bond, CompoundingConvention, DayCountConvention, MarketSnapshot, ValuationContext } from '../api/types';
import { isValidDecimalString } from './decimal';

export type FeedbackKind = 'blocking' | 'warning' | 'info' | 'unsupported' | 'missing-market' | 'backend-dependent';
export type Feedback = { kind: FeedbackKind; field: string; message: string };

export const ICMA_YIELD_HELP =
  'Only compatible yield conventions are shown. ACT/ACT ICMA remains supported for contractual coupon accrual.';

export const GENERIC_YIELD_BASES: readonly DayCountConvention[] = [
  'ACT/360', 'ACT/365F', 'ACT/ACT ISDA', '30U/360', '30E/360',
];

export function decimalSign(value: string): -1 | 0 | 1 | null {
  if (!isValidDecimalString(value)) return null;
  const coefficient = value.trim().split(/[eE]/, 1)[0] ?? '';
  return /[1-9]/.test(coefficient) ? (coefficient.startsWith('-') ? -1 : 1) : 0;
}

export function decimalIssue(value: string, label: string, domain: 'positive' | 'nonnegative' | 'finite'): string | null {
  const sign = decimalSign(value);
  if (sign === null) return `${label} must be a valid decimal.`;
  if (domain === 'positive' && sign <= 0) return `${label} must be positive.`;
  if (domain === 'nonnegative' && sign < 0) return `${label} cannot be negative.`;
  return null;
}

// Compare form inputs without converting to binary64 or expanding a scientific exponent.
export function compareDecimals(left: string, right: string): number | null {
  function parts(value: string) {
    if (value.length > 256 || !isValidDecimalString(value)) return null;
    const [coefficient = '', exponent = '0'] = value.trim().split(/[eE]/, 2);
    const [whole = '', fraction = ''] = coefficient.replace(/^[+-]/, '').split('.');
    const digits = (whole + fraction).replace(/^0+/, '');
    return {
      sign: digits ? (coefficient.startsWith('-') ? -1 : 1) : 0,
      digits,
      order: BigInt(exponent) + BigInt(digits.length - fraction.length),
    };
  }
  const a = parts(left);
  const b = parts(right);
  if (!a || !b) return null;
  if (a.sign !== b.sign) return a.sign - b.sign;
  if (!a.sign) return 0;
  if (a.order !== b.order) return a.sign * (a.order > b.order ? 1 : -1);
  const width = Math.max(a.digits.length, b.digits.length);
  const x = a.digits.padEnd(width, '0');
  const y = b.digits.padEnd(width, '0');
  return x === y ? 0 : a.sign * (x > y ? 1 : -1);
}

export function marketIssue(market: MarketSnapshot | null, context: ValuationContext | null): string | null {
  if (!context) return null;
  if (!context.valuation_date || !context.settlement_date || context.settlement_date < context.valuation_date) {
    return 'Enter a settlement date on or after the valuation date.';
  }
  const policy = context.rounding_policy;
  if (policy && policy.working_precision !== 28) return 'Set Decimal working precision to 28.';
  if (policy && [policy.price_decimal_places, policy.rate_decimal_places, policy.amount_decimal_places]
    .some((places) => !Number.isInteger(places) || places < 0 || places > 18)) {
    return 'Enter whole rounding decimal places from 0 to 18.';
  }
  if (!market) return null;
  if (market.snapshot_id !== context.snapshot_id || (context.snapshot_version != null && context.snapshot_version !== market.schema_version)) {
    return 'Select a market snapshot that matches the valuation context and schema version.';
  }
  if (market.as_of_date > context.valuation_date) return 'Select a market snapshot dated on or before valuation.';
  return null;
}

export function yieldIssue(basis: DayCountConvention | null | undefined, compounding: CompoundingConvention | undefined, frequency: string, rate?: string): string | null {
  if (!basis) return 'Select a day-count for generic yield calculations.';
  if (basis === 'ACT/ACT ICMA') return ICMA_YIELD_HELP;
  if (!GENERIC_YIELD_BASES.includes(basis)) return 'Select a compatible day-count for generic yield calculations.';
  const n = Number(frequency);
  if (compounding === 'PERIODIC' && (!Number.isInteger(n) || n < 1 || n > 12)) {
    return 'Enter a whole compounding frequency from 1 to 12.';
  }
  if (rate === undefined) return null;
  const invalidRate = decimalIssue(rate, 'Annual yield', 'finite');
  if (invalidRate) return invalidRate;
  const comparison = compounding === 'PERIODIC' ? compareDecimals(rate, String(-n)) : null;
  return comparison !== null && comparison <= 0 ? 'Annual yield must be greater than minus the compounding frequency.' : null;
}

export function bondFeedback(bond: Bond, context?: ValuationContext | null): Feedback[] {
  const issues: Feedback[] = [];
  const add = (field: string, message: string | null) => {
    if (message) issues.push({ kind: 'blocking', field, message });
  };
  add('bond_id', bond.bond_id.trim() ? null : 'Enter a bond identifier.');
  add('currency', /^[A-Za-z]{3}$/.test(bond.currency.trim()) ? null : 'Enter a three-letter currency code.');
  add('face_value', decimalIssue(bond.face_value, 'Face value', 'positive'));
  add('redemption_factor', decimalIssue(bond.redemption_factor ?? '1', 'Redemption factor', 'positive'));
  if (!bond.issue_date || !bond.maturity_date || bond.issue_date >= bond.maturity_date) {
    add('maturity_date', 'Maturity must be after the issue date.');
  }
  const start = bond.dated_date || bond.issue_date;
  if (bond.dated_date && (start < bond.issue_date || start >= bond.maturity_date)) {
    add('dated_date', 'Dated date must be on or after issue and before maturity.');
  }
  const first = bond.first_coupon_date;
  const penultimate = bond.penultimate_coupon_date;
  if (first && (first <= start || first > bond.maturity_date)) {
    add('first_coupon_date', 'First coupon must follow the accrual start and be on or before maturity.');
  }
  if (penultimate && (penultimate <= start || penultimate >= bond.maturity_date || (first && first > penultimate))) {
    add('penultimate_coupon_date', 'Penultimate coupon must fall before maturity and on or after any declared first coupon.');
  }
  if (context && (!context.valuation_date || !context.settlement_date || context.settlement_date < context.valuation_date || context.settlement_date < bond.issue_date)) {
    add('settlement_date', 'Settlement must be on or after the valuation and issue dates.');
  }
  if (bond.bond_type === 'ZERO_COUPON' && ((bond.stub_convention && bond.stub_convention !== 'NONE') || first || penultimate)) {
    add('stub_convention', 'Zero-coupon bonds require stub NONE and no explicit coupon dates. Clear the marked terms.');
  }
  if (bond.bond_type === 'FIXED_RATE') add('coupon_rate', decimalIssue(bond.coupon_rate, 'Coupon rate', 'nonnegative'));
  if (bond.bond_type === 'FLOATING_RATE') {
    add('spread', decimalIssue(bond.spread, 'Spread', 'finite'));
    if (bond.floor_rate != null) add('floor_rate', decimalIssue(bond.floor_rate, 'Floor', 'finite'));
    if (bond.cap_rate != null) add('cap_rate', decimalIssue(bond.cap_rate, 'Cap', 'finite'));
    if (bond.floor_rate != null && bond.cap_rate != null && (compareDecimals(bond.floor_rate, bond.cap_rate) ?? 0) > 0) {
      add('cap_rate', 'Cap must be on or above the floor.');
    }
    if (!bond.reference_index.trim()) add('reference_index', 'Enter a projection index.');
    if (bond.reset_frequency !== bond.coupon_frequency) add('reset_frequency', 'Select one reset per coupon period.');
    if (!Number.isInteger(bond.fixing_lag) || bond.fixing_lag < 0 || bond.fixing_lag > 366) add('fixing_lag', 'Enter a whole fixing lag from 0 to 366 business days.');
  }
  if (!Number.isInteger(bond.settlement_lag) || bond.settlement_lag < 0) add('settlement_lag', 'Enter a non-negative whole settlement lag.');
  if (bond.bond_type !== 'ZERO_COUPON' && bond.coupon_frequency === 'ZERO') add('coupon_frequency', 'Select a periodic coupon frequency.');
  return issues;
}

export function manualProvenanceAllowed(value: string): boolean {
  return value === 'assumed' || value === 'synthetic';
}
