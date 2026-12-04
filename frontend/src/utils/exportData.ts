import type { CashFlow, PresentValue, PriceView, ScenarioResult, BatchRow, DemandScenarioResult } from '../api/types';
import { buildCsv, buildSpreadsheetCsv } from './csv';

/** CSV export for single-bond pricing: authoritative strings, explicit units. */
export function priceViewToCsv(p: PriceView): string {
  const headers = [
    'bond_id', 'bond_type', 'currency', 'valuation_date', 'settlement_date', 'snapshot_id',
    'method', 'status', 'discount_curve_id', 'face_value_currency', 'dirty_monetary_price_currency',
    'clean_monetary_price_currency', 'accrued_interest_currency', 'dirty_per_100', 'clean_per_100',
    'accrued_per_100', 'eligible_cash_flow_count', 'annual_yield_annual_decimal', 'yield_day_count',
    'yield_compounding', 'compounding_frequency', 'working_precision', 'price_unit_note',
  ];
  const row = [
    p.bond_id, p.bond_type, p.currency, p.valuation_date, p.settlement_date, p.snapshot_id ?? null,
    p.method, p.status, p.discount_curve_id ?? null, p.face_value, p.dirty_monetary_price,
    p.clean_monetary_price, p.accrued_interest, p.dirty_per_100, p.clean_per_100, p.accrued_per_100,
    p.eligible_cash_flow_count, p.annual_yield ?? null, p.yield_day_count ?? null, p.yield_compounding ?? null,
    p.compounding_frequency ?? null, p.working_precision,
    `monetary in ${p.currency}; per_100 per 100 face; rates annual decimal`,
  ];
  return buildSpreadsheetCsv(headers, [row], ['bond_id', 'snapshot_id', 'discount_curve_id']);
}

/** Cash-flow table export (undiscounted obligations). */
export function cashFlowsToCsv(flows: CashFlow[]): string {
  const headers = [
    'bond_id', 'currency', 'flow_type', 'amount_currency', 'contractual_date', 'payment_date',
    'accrual_start', 'accrual_end', 'period_payment_date', 'year_fraction', 'stub', 'frequency',
    'coupon_rate_annual_decimal', 'reference_rate_annual_decimal', 'spread_annual_decimal',
    'rate_provenance', 'projection_curve_id', 'fixing_date', 'reset_date', 'projection_end', 'fixing_calendar_id',
  ];
  const rows = flows.map((f) => [
    f.bond_id, f.currency, f.flow_type, f.amount, f.contractual_date, f.payment_date,
    f.period?.accrual_start ?? null, f.period?.accrual_end ?? null, f.period?.payment_date ?? null,
    f.period?.year_fraction ?? null, f.period?.stub ?? null, f.period?.frequency ?? null,
    f.coupon_rate ?? null, f.reference_rate ?? null, f.spread ?? null,
    f.rate_provenance ?? null, f.projection_curve_id ?? null, f.period?.fixing_date ?? null,
    f.period?.reset_date ?? null, f.period?.projection_end ?? null, f.period?.fixing_calendar_id ?? null,
  ]);
  return buildSpreadsheetCsv(headers, rows, ['bond_id', 'projection_curve_id', 'fixing_calendar_id']);
}

/** Discounted cash-flow export. */
export function presentValuesToCsv(rows: PresentValue[]): string {
  const headers = [
    'payment_date', 'flow_type', 'amount_currency', 'coupon_rate_annual_decimal',
    'payment_discount_factor', 'settlement_discount_factor', 'effective_discount_factor',
    'present_value_currency', 'rate_provenance', 'currency',
  ];
  const body = rows.map((pv) => [
    pv.cash_flow.payment_date, pv.cash_flow.flow_type, pv.cash_flow.amount, pv.cash_flow.coupon_rate ?? null,
    pv.payment_discount_factor, pv.settlement_discount_factor ?? null, pv.effective_discount_factor,
    pv.present_value, pv.cash_flow.rate_provenance ?? null, pv.cash_flow.currency,
  ]);
  return buildCsv(headers, body);
}

/** Risk scenario export. */
export function scenariosToCsv(scenarios: ScenarioResult[], shockTypeLabel: string): string {
  const headers = [
    'shock_type', 'shock_bps', 'base_dirty', 'dirty_price', 'clean_price', 'monetary_change',
    'percentage_change_percent', 'duration_price', 'duration_convexity_price', 'approximation_error', 'error',
  ];
  const body = scenarios.map((s) => [
    shockTypeLabel, s.shock_bps, s.base_dirty, s.dirty_price ?? null, s.clean_price ?? null,
    s.monetary_change ?? null, s.percentage_change ?? null, s.duration_price ?? null,
    s.duration_convexity_price ?? null, s.approximation_error ?? null, s.error ?? null,
  ]);
  return buildSpreadsheetCsv(headers, body, ['shock_type', 'error']);
}

/** Batch rows export. */
export function batchRowsToCsv(rows: BatchRow[]): string {
  const headers = [
    'index', 'bond_id', 'path', 'currency', 'status', 'face_value', 'dirty_monetary_price',
    'clean_monetary_price', 'accrued_interest', 'dirty_per_100', 'clean_per_100', 'accrued_per_100',
    'eligible_cash_flow_count', 'fallback_reason', 'error_type', 'error',
  ];
  const body = rows.map((r) => [
    r.index, r.bond_id ?? null, r.path, r.price?.currency ?? null, r.price?.status ?? null,
    r.price?.face_value ?? null, r.price?.dirty_monetary_price ?? null, r.price?.clean_monetary_price ?? null,
    r.price?.accrued_interest ?? null, r.price?.dirty_per_100 ?? null, r.price?.clean_per_100 ?? null,
    r.price?.accrued_per_100 ?? null, r.price?.eligible_cash_flow_count ?? null,
    r.fallback_reason ?? null, r.error_type ?? null, r.error ?? null,
  ]);
  return buildSpreadsheetCsv(headers, body, ['bond_id', 'fallback_reason', 'error_type', 'error']);
}

/** Demand scenario export. */
export function demandScenariosToCsv(scenarios: DemandScenarioResult[]): string {
  const headers = [
    'shock_type', 'shock', 'base_price', 'base_quantity', 'scenario_price', 'scenario_quantity',
    'absolute_price_change', 'percentage_price_change', 'absolute_quantity_change',
    'percentage_quantity_change', 'error', 'currency', 'quantity_unit', 'source_type', 'source_id',
  ];
  const body = scenarios.map((s) => [
    s.shock_type, s.shock, s.base.price, s.base.quantity, s.scenario?.price ?? null, s.scenario?.quantity ?? null,
    s.absolute_price_change ?? null, s.percentage_price_change ?? null, s.absolute_quantity_change ?? null,
    s.percentage_quantity_change ?? null, s.error ?? null, s.base.scope.currency, s.base.scope.quantity_unit,
    s.base.scope.source_type, s.base.scope.source_id,
  ]);
  return buildSpreadsheetCsv(headers, body, ['shock_type', 'error', 'source_id']);
}
