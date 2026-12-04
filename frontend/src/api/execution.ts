import { buildSpreadsheetCsv } from '../utils/csv';
import { isValidDecimalString } from '../utils/decimal';

export const EXECUTION_PATH = '/api/v1/demo/execution';

export const QUOTES = {
  clean_per_100: 'Clean per 100',
  dirty_per_100: 'Dirty per 100',
  clean_monetary_price: 'Clean monetary',
  dirty_monetary_price: 'Dirty monetary',
  accrued_interest: 'Accrued interest',
} as const;

type Quote = keyof typeof QUOTES;
type Values = Record<Quote, string> & {
  bond_id: string;
  currency: string;
  eligible_cash_flow_count: number;
};

export interface ExecutionResult {
  bond_id: string;
  bond_type: string;
  actual: Values;
  expected: Values;
  comparison: string;
  validation: 'passed' | 'failed';
}

export interface ExecutionReport {
  schema_version: 1;
  execution_id: string;
  started_at_utc: string;
  status: 'passed' | 'failed';
  timings_seconds: { total: number; docker_build?: number; application_readiness?: number; sample_evaluation?: number };
  time_limit: { seconds: number; status: 'within_limit' | 'exceeded' };
  results: ExecutionResult[];
  application_url?: string;
  swagger_url?: string;
  demo_summary_url?: string;
  report_url?: string;
  container?: { id: string; name: string };
}

const quoteKeys = Object.keys(QUOTES) as Quote[];
const object = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const text = (v: unknown): v is string => typeof v === 'string' && v.trim() !== '';
const number = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && v >= 0;
const status = (v: unknown) => v === 'passed' || v === 'failed';
const values = (v: unknown) => object(v) && text(v.currency) && text(v.bond_id) &&
  number(v.eligible_cash_flow_count) && Number.isInteger(v.eligible_cash_flow_count) &&
  quoteKeys.every((key) => typeof v[key] === 'string' && isValidDecimalString(v[key]));

function result(v: unknown): boolean {
  return object(v) && text(v.bond_id) && text(v.bond_type) && text(v.comparison) &&
    status(v.validation) && values(v.actual) && values(v.expected);
}

export function parseExecutionReport(v: unknown): ExecutionReport {
  if (!object(v) || v.schema_version !== 1) throw new Error('Unsupported execution report schema.');
  const times = v.timings_seconds;
  const limit = v.time_limit;
  if (!text(v.execution_id) || !text(v.started_at_utc) || !Number.isFinite(Date.parse(v.started_at_utc)) ||
      !status(v.status) || !object(times) || !number(times.total) ||
      !['docker_build', 'application_readiness', 'sample_evaluation'].every((key) => times[key] == null || number(times[key])) ||
      !object(limit) || !number(limit.seconds) || limit.seconds === 0 ||
      !(limit.status === 'within_limit' || limit.status === 'exceeded') ||
      !Array.isArray(v.results) || !v.results.every(result) ||
      (v.status === 'passed' && (v.results.length === 0 || v.results.some((row) => row.validation !== 'passed')))) {
    throw new Error('Invalid execution report data.');
  }
  return v as unknown as ExecutionReport;
}

export function executionBudget(report: ExecutionReport) {
  const elapsed = report.timings_seconds.total;
  const limit = report.time_limit.seconds;
  return { remaining: Math.max(0, limit - elapsed), percent: elapsed / limit * 100 };
}

export function executionCsv(report: ExecutionReport): string {
  return buildSpreadsheetCsv(
    ['bond_id', 'bond_type', 'metric', 'actual_currency', 'expected_currency', 'actual', 'expected', 'comparison', 'validation'],
    report.results.flatMap((r) => quoteKeys.map((key) => [
      r.bond_id, r.bond_type, key, r.actual.currency, r.expected.currency,
      r.actual[key], r.expected[key], r.comparison, r.validation,
    ])),
    ['bond_id', 'bond_type', 'actual_currency', 'expected_currency', 'comparison'],
  );
}
