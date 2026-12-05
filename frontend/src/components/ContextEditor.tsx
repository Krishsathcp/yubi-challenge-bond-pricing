import { Field } from './Field';
import { ICMA_YIELD_HELP } from '../utils/compatibility';
import type { CompoundingConvention, DayCountConvention, PriceQuoteBasis, ValuationContext } from '../api/types';

const COMPOUNDING: CompoundingConvention[] = ['SIMPLE', 'PERIODIC', 'CONTINUOUS'];
const DAY_COUNTS: DayCountConvention[] = ['ACT/360', 'ACT/365F', 'ACT/ACT ISDA', 'ACT/ACT ICMA', '30U/360', '30E/360'];

export function ContextEditor({
  context,
  onChange,
  showYieldConventions = false,
  disabled,
}: {
  context: ValuationContext;
  onChange: (c: ValuationContext) => void;
  showYieldConventions?: boolean;
  disabled?: boolean;
}) {
  const rounding = context.rounding_policy ?? {
    working_precision: 28,
    price_decimal_places: 6,
    rate_decimal_places: 8,
    amount_decimal_places: 4,
    rounding_mode: 'HALF_UP' as const,
  };
  const setRounding = (key: string, value: number | string) =>
    onChange({ ...context, rounding_policy: { ...rounding, [key]: value } });

  return (
    <fieldset disabled={disabled}>
      <legend>Valuation context</legend>
      <div className="form-grid">
        <Field label="Valuation date" help="ISO calendar date of valuation.">
          <input type="date" value={context.valuation_date} onChange={(e) => onChange({ ...context, valuation_date: e.target.value })} />
        </Field>
        <Field label="Settlement date" help="ISO calendar date; payments strictly after settlement are eligible.">
          <input type="date" value={context.settlement_date} onChange={(e) => onChange({ ...context, settlement_date: e.target.value })} />
        </Field>
        <Field label="Snapshot identifier" help="Market snapshot ID sent in context; must match selected market.">
          <input value={context.snapshot_id} onChange={(e) => onChange({ ...context, snapshot_id: e.target.value })} />
        </Field>
        <Field label="Snapshot version" help="Optional schema version.">
          <input value={context.snapshot_version ?? ''} onChange={(e) => onChange({ ...context, snapshot_version: e.target.value === '' ? null : e.target.value })} />
        </Field>
        <Field label="Price quote basis" help="Output quote basis.">
          <select value={context.price_quote_basis ?? 'PER_100'} onChange={(e) => onChange({ ...context, price_quote_basis: e.target.value as PriceQuoteBasis })}>
            <option value="PER_100">PER_100</option>
            <option value="TOTAL_MONETARY">TOTAL_MONETARY</option>
          </select>
        </Field>
        {showYieldConventions ? (
          <>
            <Field label="Yield compounding" help="Generic time-based yield convention; not street-yield.">
              <select value={context.yield_compounding ?? 'PERIODIC'} onChange={(e) => onChange({ ...context, yield_compounding: e.target.value as CompoundingConvention })}>
                {COMPOUNDING.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </Field>
            <Field label="Yield day-count" help={ICMA_YIELD_HELP}>
              <select value={context.yield_day_count ?? ''} onChange={(e) => onChange({ ...context, yield_day_count: e.target.value === '' ? null : (e.target.value as DayCountConvention) })}>
                <option value="">Select yield day-count</option>
                {DAY_COUNTS.map((d) => <option key={d} value={d} disabled={d === 'ACT/ACT ICMA'}>{d}</option>)}
              </select>
            </Field>
          </>
        ) : null}
      </div>

      <details className="rounding">
        <summary>Rounding policy</summary>
        <div className="form-grid">
          <Field label="Working precision" unit="digits" help="The pricing and analytics engines require 28 working digits.">
            <input type="number" min={28} max={28} value={Number.isNaN(rounding.working_precision) ? '' : rounding.working_precision} readOnly={rounding.working_precision === 28} onChange={(e) => setRounding('working_precision', e.target.valueAsNumber)} />
          </Field>
          <Field label="Price decimal places">
            <input type="number" min={0} max={18} value={Number.isNaN(rounding.price_decimal_places) ? '' : rounding.price_decimal_places} onChange={(e) => setRounding('price_decimal_places', e.target.valueAsNumber)} />
          </Field>
          <Field label="Rate decimal places">
            <input type="number" min={0} max={18} value={Number.isNaN(rounding.rate_decimal_places) ? '' : rounding.rate_decimal_places} onChange={(e) => setRounding('rate_decimal_places', e.target.valueAsNumber)} />
          </Field>
          <Field label="Amount decimal places">
            <input type="number" min={0} max={18} value={Number.isNaN(rounding.amount_decimal_places) ? '' : rounding.amount_decimal_places} onChange={(e) => setRounding('amount_decimal_places', e.target.valueAsNumber)} />
          </Field>
          <Field label="Rounding mode">
            <select value={rounding.rounding_mode} onChange={(e) => setRounding('rounding_mode', e.target.value)}>
              <option value="HALF_UP">HALF_UP</option>
              <option value="HALF_EVEN">HALF_EVEN</option>
            </select>
          </Field>
        </div>
      </details>
    </fieldset>
  );
}
