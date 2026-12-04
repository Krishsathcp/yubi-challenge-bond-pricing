import type { PriceView } from '../api/types';
import { formatDecimalDisplay, formatMoney, formatRateAsPercent } from '../utils/decimal';
import { StatCard } from './StatCard';
import { StatusBadge } from './StatusBadge';

/** Renders authoritative Decimal-string results; raw strings shown alongside. */
export function PriceResultCard({ price, executionPath }: { price: PriceView; executionPath?: string }) {
  const cur = price.currency;
  return (
    <div className="price-result">
      <div className="price-result-header">
        <div>
          <strong className="mono">{price.bond_id}</strong>{' '}
          <span className="muted">{price.bond_type} · {cur}</span>
        </div>
        <div className="badge-row">
          <StatusBadge status={price.status} />
          <StatusBadge status={price.method} />
          {executionPath ? <StatusBadge status={executionPath} /> : null}
        </div>
      </div>

      <div className="stat-grid">
        <StatCard label={`Clean price per 100`} value={formatMoney(price.clean_per_100)} hint={`raw ${price.clean_per_100}`} />
        <StatCard label={`Dirty price per 100`} value={formatMoney(price.dirty_per_100)} hint={`raw ${price.dirty_per_100}`} />
        <StatCard label={`Accrued per 100`} value={formatMoney(price.accrued_per_100)} hint={`raw ${price.accrued_per_100}`} />
        <StatCard label={`Clean monetary (${cur})`} value={formatMoney(price.clean_monetary_price)} hint={`raw ${price.clean_monetary_price}`} />
        <StatCard label={`Dirty monetary (${cur})`} value={formatMoney(price.dirty_monetary_price)} hint={`raw ${price.dirty_monetary_price}`} />
        <StatCard label={`Accrued interest (${cur})`} value={formatMoney(price.accrued_interest)} hint={`raw ${price.accrued_interest}`} />
        <StatCard label="Face value" value={formatMoney(price.face_value)} hint={cur} />
        <StatCard label="Eligible cash flows" value={price.eligible_cash_flow_count} />
      </div>

      {/* Reconciliation: dirty = clean + accrued */}
      <table className="data-table reconciliation">
        <thead>
          <tr><th>Reconciliation</th><th className="num">Per 100</th><th className="num">Monetary ({cur})</th></tr>
        </thead>
        <tbody>
          <tr><td>Clean price</td><td className="num raw" title={price.clean_per_100}>{price.clean_per_100}</td><td className="num raw" title={price.clean_monetary_price}>{price.clean_monetary_price}</td></tr>
          <tr><td>+ Accrued interest</td><td className="num raw" title={price.accrued_per_100}>{price.accrued_per_100}</td><td className="num raw" title={price.accrued_interest}>{price.accrued_interest}</td></tr>
          <tr className="total"><td>= Dirty price</td><td className="num raw" title={price.dirty_per_100}>{price.dirty_per_100}</td><td className="num raw" title={price.dirty_monetary_price}>{price.dirty_monetary_price}</td></tr>
        </tbody>
      </table>
      <p className="muted small">
        dirty = clean + accrued · values are backend Decimal strings (28-digit working precision; output rounding per rounding policy) ·
        pricing method {price.method} · snapshot {price.snapshot_id ?? '—'} · curve {price.discount_curve_id ?? '—'}
        {price.method === 'EXPLICIT_YIELD' ? ` · annual yield ${formatRateAsPercent(price.annual_yield)} (${price.annual_yield}) · ${price.yield_day_count ?? ''} ${price.yield_compounding ?? ''}${price.compounding_frequency ? `×${price.compounding_frequency}` : ''}` : ''}
      </p>
      <p className="muted small mono" data-testid="formatted-example">
        Displayed rounded: clean/100 {formatDecimalDisplay(price.clean_per_100)} · original string preserved for export.
      </p>
    </div>
  );
}
