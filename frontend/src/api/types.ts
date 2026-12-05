/**
 * TypeScript contract for the verified BondEngine FastAPI service.
 *
 * Mirrors docs/openapi.json (Phase 10A). Authoritative financial values are
 * decimal strings; JavaScript `number` is never used for money, rates, prices,
 * discount factors, or Decimal risk outputs. Numbers are only used for integer
 * counts, dates-as-ISO-strings, timing and binary64 statistics.
 */

/** A decimal value serialized as a string by the backend. */
export type DecimalString = string;

// ---------------------------------------------------------------- enums
export type BondType = 'FIXED_RATE' | 'ZERO_COUPON' | 'FLOATING_RATE';
export type CouponFrequency = 'ANNUAL' | 'SEMIANNUAL' | 'QUARTERLY' | 'MONTHLY' | 'ZERO';
export type DayCountConvention =
  | 'ACT/360'
  | 'ACT/365F'
  | 'ACT/ACT ISDA'
  | 'ACT/ACT ICMA'
  | '30U/360'
  | '30E/360';
export type BusinessDayConvention =
  | 'UNADJUSTED'
  | 'FOLLOWING'
  | 'MODIFIED_FOLLOWING'
  | 'PRECEDING'
  | 'MODIFIED_PRECEDING';
export type StubConvention = 'NONE' | 'SHORT_FRONT' | 'LONG_FRONT' | 'SHORT_BACK' | 'LONG_BACK';
export type CompoundingConvention = 'SIMPLE' | 'PERIODIC' | 'CONTINUOUS';
export type RoundingMode = 'HALF_UP' | 'HALF_EVEN';
export type PriceQuoteBasis = 'PER_100' | 'TOTAL_MONETARY';
export type PricingMethod = 'MARKET_CURVE' | 'EXPLICIT_YIELD';
export type PricingStatus = 'ACTIVE' | 'INACTIVE';
export type CashFlowType = 'COUPON' | 'PRINCIPAL';
export type RateProvenance = 'OBSERVED' | 'PROJECTED';
export type SolverStatus =
  | 'CONVERGED'
  | 'INVALID_TARGET'
  | 'INACTIVE'
  | 'UNSUPPORTED_CASH_FLOWS'
  | 'NO_BRACKET'
  | 'NUMERICAL_FAILURE'
  | 'ITERATION_LIMIT';
export type ExecutionPath = 'NUMPY_FLOAT64' | 'DECIMAL_REFERENCE' | 'DECIMAL_FALLBACK' | 'ERROR';
export type BatchMode = 'auto' | 'optimized' | 'reference';
export type ErrorPolicy = 'fail-fast' | 'collect-errors';
export type ShockType = 'YIELD' | 'DISCOUNT_ONLY';
export type PriceType = 'CLEAN' | 'DIRTY';
export type AnalyticsQuoteBasis = 'PER_100' | 'TOTAL_MONETARY';
export type CurveValueType = 'DISCOUNT_FACTOR' | 'ZERO_RATE' | 'FORWARD_RATE';
export type InterpolationPolicy = 'LINEAR_ZERO' | 'LOG_LINEAR_DF' | 'PIECEWISE_CONSTANT_FORWARD';
export type ExtrapolationPolicy = 'NONE' | 'FLAT_ZERO' | 'LINEAR_ZERO';
export type DemandSourceType = 'observed' | 'simulated' | 'synthetic' | 'assumed';
export type QuantityUnit = 'BOND_UNITS' | 'FACE_NOTIONAL';
export type DemandPriceBasis = 'CLEAN_PER_100' | 'CLEAN_MONETARY';

// ---------------------------------------------------------------- bonds
export interface BondBase {
  bond_id: string;
  currency: string;
  /** Decimal string; never coerced to JS number for submission. */
  face_value: DecimalString;
  issue_date: string;
  maturity_date: string;
  redemption_factor?: DecimalString;
  day_count: DayCountConvention;
  business_day: BusinessDayConvention;
  calendar_id: string;
  settlement_lag: number;
  end_of_month?: boolean;
  stub_convention?: StubConvention;
  dated_date?: string | null;
  first_coupon_date?: string | null;
  penultimate_coupon_date?: string | null;
}

export interface FixedRateBond extends BondBase {
  bond_type: 'FIXED_RATE';
  coupon_rate: DecimalString;
  coupon_frequency: CouponFrequency;
}

export interface ZeroCouponBond extends BondBase {
  bond_type: 'ZERO_COUPON';
  coupon_frequency?: 'ZERO';
}

export interface FloatingRateBond extends BondBase {
  bond_type: 'FLOATING_RATE';
  coupon_frequency: CouponFrequency;
  reference_index: string;
  spread: DecimalString;
  reset_frequency: CouponFrequency;
  fixing_lag: number;
  fixing_calendar_id: string;
  reset_convention?: BusinessDayConvention;
  floor_rate?: DecimalString | null;
  cap_rate?: DecimalString | null;
}

export type Bond = FixedRateBond | ZeroCouponBond | FloatingRateBond;

// ---------------------------------------------------------------- context
export interface RoundingPolicy {
  working_precision: number;
  price_decimal_places: number;
  rate_decimal_places: number;
  amount_decimal_places: number;
  rounding_mode: RoundingMode;
}

export interface ValuationContext {
  valuation_date: string;
  settlement_date: string;
  snapshot_id: string;
  snapshot_version?: string | null;
  yield_compounding?: CompoundingConvention;
  yield_day_count?: DayCountConvention | null;
  rounding_policy?: RoundingPolicy;
  price_quote_basis?: PriceQuoteBasis;
}

// ---------------------------------------------------------------- market data
export interface CurveNode {
  node_date: string;
  value: DecimalString;
}

export interface InterestRateCurve {
  curve_id: string;
  currency: string;
  as_of_date: string;
  value_type: CurveValueType;
  day_count: DayCountConvention;
  compounding: CompoundingConvention;
  interpolation: InterpolationPolicy;
  extrapolation: ExtrapolationPolicy;
  nodes: CurveNode[];
  compounding_frequency?: number | null;
  forward_tenor_months?: number | null;
}

export interface FixingObservation {
  index_name: string;
  fixing_date: string;
  rate: DecimalString;
}

export interface ProjectionCurveBinding {
  index_name: string;
  curve: InterestRateCurve;
  index_day_count?: DayCountConvention | null;
}

// ---------------------------------------------------------------- demand (market-level dataset)
export interface DemandScope {
  bond_id: string;
  currency: string;
  price_basis?: DemandPriceBasis;
  quantity_unit: QuantityUnit;
  investor_segment: string;
  regime: string;
  source_type: DemandSourceType;
  source_id: string;
}

export interface DemandObservation {
  price: DecimalString;
  quantity: DecimalString;
  observation_id: string;
  observation_date: string;
}

export interface DemandSeries {
  scope: DemandScope;
  observations: DemandObservation[];
}

export interface DemandModelParameters {
  scope: DemandScope;
  baseline_price: DecimalString;
  baseline_quantity: DecimalString;
  elasticity: DecimalString;
  effective_date?: string | null;
}

export interface DemandDataset {
  dataset_id: string;
  bond_id: string;
  source_type: DemandSourceType;
  seed?: number | null;
  observations: DemandObservation[];
}

export interface MarketSnapshot {
  snapshot_id: string;
  schema_version?: string;
  as_of_date: string;
  provenance: string;
  discount_curves: InterestRateCurve[];
  projection_curves: ProjectionCurveBinding[];
  fixings: FixingObservation[];
  demand_datasets?: DemandDataset[];
}

// ---------------------------------------------------------------- samples
export interface SamplesResponse {
  provenance: string;
  bonds: Bond[];
  market: MarketSnapshot;
  context: ValuationContext;
  demand_models: DemandModelParameters[];
  demand_observations: DemandSeries[];
}

export interface SampleBondsResponse {
  provenance: string;
  count: number;
  bonds: Bond[];
}

// ---------------------------------------------------------------- system
export interface HealthResponse {
  status: string;
  package_name: string;
  version: string;
  engine_phase: string;
  prototype_notice: string;
}

export interface CapabilitiesResponse {
  phase: string;
  pricing_implemented: boolean;
  batch_implemented: boolean;
  demand_implemented: boolean;
  supported_bond_types: string[];
  supported_day_counts: string[];
  supported_business_day_conventions: string[];
  supported_frequencies: string[];
  supported_stubs: string[];
  supported_compounding: string[];
  batch_modes: string[];
  error_policies: string[];
  prototype_limits: Record<string, number>;
  known_limitations: string[];
}

export interface BenchmarkWorkload {
  family: string;
  bonds: number;
  cash_flows: number;
  unique_schedule_signatures: number;
  decimal_median_s: number;
  hybrid_median_s: number;
  speedup: number;
  bonds_per_sec: number;
  flows_per_sec: number;
}

export interface BenchmarkEvidence {
  source_document: string;
  provenance: string;
  market_data: string;
  environment: Record<string, string | number>;
  methodology: string;
  workloads: BenchmarkWorkload[];
  kernel_median_ms_at_100k: Record<string, number>;
  memory_at_100k_mib: Record<string, number>;
  numerical_verification: Record<string, number>;
}

export interface ValidationEvidence {
  source_document: string;
  provenance: string;
  historical_phase9_counts: Record<string, number>;
  tolerance_policy: Record<string, string>;
  determinism_and_precision: Record<string, string>;
  supported_scope: string[];
  known_limitations: string[];
}

// ---------------------------------------------------------------- validate
export interface ValidateRequest {
  check_schedules?: boolean;
  bonds?: Bond[];
  bonds_csv?: string;
  market?: MarketSnapshot;
  context?: ValuationContext;
}

export interface ValidateResponse {
  valid: boolean;
  bonds_count?: number | null;
  by_type?: Record<string, number> | null;
  currencies?: string[] | null;
  snapshot_id?: string | null;
  valuation_date?: string | null;
  settlement_date?: string | null;
  cross_check?: string | null;
}

// ---------------------------------------------------------------- pricing
export interface PriceRequestPayload {
  bond: Bond;
  market?: MarketSnapshot | null;
  context?: ValuationContext | null;
  annual_yield?: DecimalString | null;
  yield_day_count?: DayCountConvention | null;
  yield_compounding?: CompoundingConvention | null;
  compounding_frequency?: number | null;
  discount_curve_id?: string | null;
  include_details?: boolean;
}

export interface ReferencePeriod {
  start: string;
  end: string;
}

export interface CouponPeriod {
  sequence: number;
  accrual_start: string;
  accrual_end: string;
  payment_date: string;
  reference_periods: ReferencePeriod[];
  frequency: CouponFrequency;
  year_fraction: DecimalString;
  stub: StubConvention;
  payment_calendar_id: string;
  fixing_calendar_id?: string | null;
  reset_date?: string | null;
  fixing_date?: string | null;
  projection_end?: string | null;
}

export interface CashFlow {
  bond_id: string;
  currency: string;
  flow_type: CashFlowType;
  amount: DecimalString;
  contractual_date: string;
  payment_date: string;
  period?: CouponPeriod | null;
  coupon_rate?: DecimalString | null;
  reference_rate?: DecimalString | null;
  spread?: DecimalString | null;
  rate_provenance?: RateProvenance | null;
  projection_curve_id?: string | null;
}

export interface Accrual {
  cash_flow: CashFlow;
  earned_through: string;
  year_fraction: DecimalString;
  amount: DecimalString;
}

export interface PresentValue {
  cash_flow: CashFlow;
  payment_discount_factor: DecimalString;
  settlement_discount_factor?: DecimalString | null;
  effective_discount_factor: DecimalString;
  present_value: DecimalString;
}

export interface PriceView {
  bond_id: string;
  bond_type: BondType;
  currency: string;
  valuation_date: string;
  settlement_date: string;
  snapshot_id?: string | null;
  method: PricingMethod;
  status: PricingStatus;
  discount_curve_id?: string | null;
  face_value: DecimalString;
  dirty_monetary_price: DecimalString;
  clean_monetary_price: DecimalString;
  accrued_interest: DecimalString;
  dirty_per_100: DecimalString;
  clean_per_100: DecimalString;
  accrued_per_100: DecimalString;
  eligible_cash_flow_count: number;
  present_values?: PresentValue[] | null;
  accruals?: Accrual[] | null;
  annual_yield?: DecimalString | null;
  yield_day_count?: DayCountConvention | null;
  yield_compounding?: CompoundingConvention | null;
  compounding_frequency?: number | null;
  working_precision: number;
}

export interface PriceResponse {
  pricing_implemented?: boolean;
  execution_path?: string;
  result: PriceView;
}

export interface CashFlowsRequest {
  bond: Bond;
  market?: MarketSnapshot | null;
  context?: ValuationContext | null;
}

export interface CashFlowsResponse {
  bond_id: string;
  currency: string;
  settlement_date?: string | null;
  eligible_count: number;
  cash_flows: CashFlow[];
}

// ---------------------------------------------------------------- batch
export interface BatchRequestPayload {
  bonds?: Bond[];
  bonds_csv?: string;
  market?: MarketSnapshot | null;
  context?: ValuationContext | null;
  mode?: BatchMode;
  chunk_size?: number;
  include_details?: boolean;
  error_policy?: ErrorPolicy;
  annual_yield?: DecimalString | null;
  compounding_frequency?: number | null;
}

export interface BatchPrice {
  currency: string;
  status: PricingStatus;
  discount_curve_id?: string | null;
  face_value: DecimalString;
  dirty_monetary_price: DecimalString;
  clean_monetary_price: DecimalString;
  accrued_interest: DecimalString;
  dirty_per_100: DecimalString;
  clean_per_100: DecimalString;
  accrued_per_100: DecimalString;
  eligible_cash_flow_count: number;
  present_values?: PresentValue[] | null;
  accruals?: Accrual[] | null;
}

export interface BatchRow {
  index: number;
  bond_id?: string | null;
  path: ExecutionPath;
  price?: BatchPrice | null;
  fallback_reason?: string | null;
  error_type?: string | null;
  error?: string | null;
}

export interface CacheStats {
  hits: number;
  misses: number;
  entries: number;
  capacity: number;
  shallow_bytes?: number | null;
}

export interface BatchResponse {
  requested_mode: string;
  method: string;
  chunk_size: number;
  valuation_date: string;
  settlement_date: string;
  snapshot_id?: string | null;
  total_positions: number;
  succeeded_positions: number;
  failed_positions: number;
  path_counts: Record<string, number>;
  fallback_reasons: Record<string, number>;
  elapsed_ms: number;
  throughput_bonds_per_sec: number;
  rows: BatchRow[];
  schedule_cache: CacheStats;
  discount_cache: CacheStats;
  fixing_projection_cache: CacheStats;
}

// ---------------------------------------------------------------- analytics
export interface AnalyticsRequestPayload {
  bond: Bond;
  market?: MarketSnapshot | null;
  context?: ValuationContext | null;
  target_price?: DecimalString | null;
  quote_basis?: AnalyticsQuoteBasis;
  price_type?: PriceType;
  yield_day_count?: DayCountConvention | null;
  yield_compounding?: CompoundingConvention | null;
  compounding_frequency?: number | null;
  shocks_bps?: Array<DecimalString> | null;
}

export interface YieldRequest {
  target_price: DecimalString;
  quote_basis: AnalyticsQuoteBasis;
  price_type: PriceType;
  max_iterations: number;
  max_expansions: number;
}

export interface YieldResult {
  request: YieldRequest;
  status: SolverStatus;
  annual_yield?: DecimalString | null;
  iterations?: number;
  bracket_expansions?: number;
  residual_per_100?: DecimalString | null;
  target_dirty_per_100?: DecimalString | null;
}

export interface YieldRisk {
  dirty_price: DecimalString;
  macaulay_duration?: DecimalString | null;
  yield_duration?: DecimalString | null;
  convexity?: DecimalString | null;
  dv01_analytic: DecimalString;
  dv01_central?: DecimalString | null;
  dv01_analytic_per_100: DecimalString;
  dv01_central_per_100?: DecimalString | null;
  diagnostics: string[];
}

export interface ScenarioResult {
  shock_bps: DecimalString;
  shock_type: ShockType;
  base_dirty: DecimalString;
  dirty_price?: DecimalString | null;
  clean_price?: DecimalString | null;
  monetary_change?: DecimalString | null;
  percentage_change?: DecimalString | null;
  duration_price?: DecimalString | null;
  duration_convexity_price?: DecimalString | null;
  approximation_error?: DecimalString | null;
  error?: string | null;
}

export interface CurveRisk {
  pv01?: DecimalString | null;
  pv01_per_100?: DecimalString | null;
  scenarios: ScenarioResult[];
  shock_basis?: DayCountConvention;
  assumption?: string;
  diagnostics?: string[];
}

export interface AnalyticsView {
  base_price: PriceView;
  implied_yield: YieldResult;
  yield_day_count: DayCountConvention;
  yield_compounding: CompoundingConvention;
  compounding_frequency?: number | null;
  current_yield?: DecimalString | null;
  yield_risk?: YieldRisk | null;
  curve_risk: CurveRisk;
  yield_scenarios: ScenarioResult[];
  diagnostics: string[];
}

export interface AnalyticsResponse {
  yield_assumption: string;
  result: AnalyticsView;
}

// ---------------------------------------------------------------- demand
export interface DemandEstimate {
  scope: DemandScope;
  price: DecimalString;
  quantity: DecimalString;
  elasticity: DecimalString;
  derivative: DecimalString;
  classification: string;
  model_type: string;
  indicative_value?: DecimalString | null;
  price_quantity_index?: DecimalString | null;
  diagnostics: string[];
}

export interface DemandScenarioResult {
  shock_type: string;
  shock: DecimalString;
  base: DemandEstimate;
  scenario?: DemandEstimate | null;
  absolute_price_change?: DecimalString | null;
  percentage_price_change?: DecimalString | null;
  absolute_quantity_change?: DecimalString | null;
  percentage_quantity_change?: DecimalString | null;
  error?: string | null;
}

export interface DemandEvaluateRequest {
  model: DemandModelParameters;
  price: DecimalString;
  face_value?: DecimalString | null;
  shocks?: DecimalString[] | null;
}

export interface DemandEvaluationResponse {
  estimate: DemandEstimate;
  scenarios?: DemandScenarioResult[] | null;
}

export interface DemandArcRequest {
  series: DemandSeries;
  first_id: string;
  second_id: string;
  as_of?: string | null;
}

export interface ArcElasticity {
  scope: DemandScope;
  observation_ids: [string, string];
  elasticity: DecimalString;
  quantity_midpoint_change: DecimalString;
  price_midpoint_change: DecimalString;
}

export interface DemandFitRequest {
  series: DemandSeries;
  as_of?: string | null;
  predict_price?: DecimalString | null;
}

export interface ElasticityEstimate {
  scope: DemandScope;
  sample_size: number;
  latest_observation_date: string;
  price_range: [DecimalString, DecimalString];
  quantity_range: [DecimalString, DecimalString];
  intercept: number;
  elasticity: number;
  r_squared?: number | null;
  residual_sum_squares: number;
  residual_standard_error: number;
  elasticity_standard_error?: number | null;
  reference_price: DecimalString;
  reference_quantity: DecimalString;
  relative_log_intercept: number;
  diagnostics: string[];
  numerical_policy?: string;
  prediction_semantics?: string;
}

export interface DemandFitResponse {
  fit: ElasticityEstimate;
  prediction?: DemandEstimate | null;
}

export interface DemandPortfolioRequest {
  bonds?: Bond[];
  market?: MarketSnapshot | null;
  context?: ValuationContext | null;
  models?: DemandModelParameters[] | null;
  observations?: DemandSeries[] | null;
  fit_series_ids?: string[] | null;
  convert_price?: boolean;
  yield_day_count?: DayCountConvention | null;
  yield_compounding?: CompoundingConvention | null;
  compounding_frequency?: number | null;
  rate_shocks_bps?: DecimalString[] | null;
}

export interface DemandBondView {
  pricing: PriceView;
  status: string;
  estimate?: DemandEstimate | null;
  price_scenarios: DemandScenarioResult[];
  rate_scenarios: DemandScenarioResult[];
  diagnostics: string[];
  rate_assumption?: string | null;
}

export interface DemandPortfolioResponse {
  snapshot_id: string;
  valuation_date: string;
  settlement_date: string;
  count: number;
  bonds: DemandBondView[];
}

// ---------------------------------------------------------------- errors
export interface ApiErrorResponse {
  error_code: string;
  message: string;
  field?: string | null;
  bond_id?: string | null;
  position?: number | null;
  context?: Record<string, unknown>;
}
