/** Clear unit labelling to avoid confusing rates, percentages, bps, money, price. */

export const UNIT_LABELS = {
  annualDecimalRate: 'Annual decimal rate (e.g. 0.0525 = 5.25%)',
  percentage: 'Percent (%)',
  basisPoints: 'Basis points (1 bp = 0.01%; 100 bps = 1%)',
  monetary: 'Currency amount (face-value units)',
  per100: 'Price per 100 face value',
  discountFactor: 'Discount factor (dimensionless; 1 = no discounting)',
  yearFraction: 'Year fraction (per convention; dimensionless)',
  dv01: 'DV01 (currency per 1 bp rate move)',
  pv01: 'PV01 (currency per 1 bp parallel shift)',
  durationYears: 'Duration in years',
  convexity: 'Convexity (1/years²)',
  quantityUnit: 'Quantity unit (BOND_UNITS or FACE_NOTIONAL)',
} as const;

/** Currency label; never mix currencies in one total. */
export function currencyLabel(currency: string | null | undefined): string {
  return currency ? ` ${currency}` : '';
}

export const CURVE_UNIT_LABELS: Record<string, string> = {
  DISCOUNT_FACTOR: 'Discount factor',
  ZERO_RATE: 'Zero rate (annual decimal)',
  FORWARD_RATE: 'Forward rate (annual decimal)',
};
