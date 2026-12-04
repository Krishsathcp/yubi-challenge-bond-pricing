import type { Bond } from '../api/types';
import { buildCsv } from './csv';

// Column names accepted by parse_bonds_csv, in template order.
export const portfolioColumns = [
  'bond_id', 'bond_type', 'currency', 'face_value', 'issue_date', 'maturity_date',
  'coupon_rate', 'coupon_frequency', 'day_count', 'business_day', 'calendar_id',
  'settlement_lag', 'end_of_month', 'stub_convention', 'redemption_factor',
  'dated_date', 'first_coupon_date', 'penultimate_coupon_date', 'reference_index',
  'spread', 'reset_frequency', 'fixing_lag', 'fixing_calendar_id', 'reset_convention',
  'floor_rate', 'cap_rate',
] as const;

export function portfolioTemplates(bonds: readonly Bond[]) {
  const examples = ['FIXED_RATE', 'ZERO_COUPON', 'FLOATING_RATE'].flatMap((kind) => {
    const bond = bonds.find((candidate) => candidate.bond_type === kind);
    return bond ? [bond] : [];
  });
  const csv = buildCsv([...portfolioColumns], examples.map((bond) => portfolioColumns.map((key) => {
    const value = bond[key as keyof Bond];
    return typeof value === 'boolean' ? String(value) : value;
  })));
  return { bonds: examples, csv };
}
