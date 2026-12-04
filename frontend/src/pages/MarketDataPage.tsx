import { useMemo, useState } from 'react';
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Upload } from 'lucide-react';
import { validateInputs } from '../api/client';
import type { InterestRateCurve, MarketSnapshot, ValidateResponse } from '../api/types';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { PageHeader } from '../components/PageHeader';
import { StatCard } from '../components/StatCard';
import { StatusBadge } from '../components/StatusBadge';
import { SyntheticBanner } from '../components/SyntheticBanner';
import { useWorkspace } from '../hooks/WorkspaceContext';
import { CURVE_UNIT_LABELS } from '../utils/units';
import { parseFinancialJson, toChartNumber } from '../utils/decimal';

export function MarketDataPage() {
  const ws = useWorkspace();
  const [custom, setCustom] = useState<MarketSnapshot | null>(null);
  const [customName, setCustomName] = useState<string | null>(null);
  const [validation, setValidation] = useState<ValidateResponse | null>(null);
  const [validateError, setValidateError] = useState<unknown>(null);
  const [validating, setValidating] = useState(false);

  const market = custom ?? ws.market;

  async function onUpload(file: File) {
    setValidateError(null); setValidation(null);
    try {
      const text = await file.text();
      const parsed = parseFinancialJson(text, ['value', 'rate']) as MarketSnapshot | null;
      if (!parsed) throw new Error("A market snapshot is required.");
      const res = await validateInputs({ market: parsed });
      if (!res.valid) throw new Error('A valid market snapshot is required.');
      setValidation(res);
      setCustom(parsed);
      setCustomName(file.name);
    } catch (err) {
      setValidateError(new Error(`Could not parse market snapshot JSON: ${err instanceof Error ? err.message : String(err)}`));
    }
  }

  async function runValidate() {
    if (!market) return;
    setValidating(true); setValidateError(null);
    try {
      const res = await validateInputs({ market, context: custom ? undefined : ws.context ?? undefined });
      setValidation(res);
    } catch (err) { setValidateError(err); setValidation(null); } finally { setValidating(false); }
  }

  if (!market) return <div className="page"><PageHeader title="Market Data" /><EmptyState title="No market snapshot" /></div>;

  return (
    <div className="page">
      <PageHeader
        title="Market Data"
        subtitle="Actual synthetic market snapshot from GET /samples/market. Discount factors and rates are separate, explicitly-labelled series."
        actions={<div className="badge-row"><label className="btn btn--small"><Upload size={14} /> Upload snapshot<input type="file" accept=".json,application/json" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void onUpload(f); }} /></label>{custom ? <button className="btn btn--small" type="button" onClick={() => { setCustom(null); setCustomName(null); setValidation(null); }}>Reset</button> : null}</div>}
      />
      <SyntheticBanner provenance={market.provenance} />
      {customName ? <p className="muted small">Custom snapshot loaded: <strong>{customName}</strong>. Pricing pages use the workspace snapshot. This upload is for inspection and validation.</p> : null}

      <div className="stat-grid">
        <StatCard label="Snapshot identifier" value={market.snapshot_id} />
        <StatCard label="As-of date" value={market.as_of_date} />
        <StatCard label="Schema version" value={market.schema_version ?? '—'} />
        <StatCard label="Provenance" value={<span className="small">{market.provenance}</span>} />
        <StatCard label="Discount curves" value={market.discount_curves.length} />
        <StatCard label="Projection curves" value={market.projection_curves.length} />
        <StatCard label="Historical fixings" value={market.fixings.length} />
        <StatCard label="Demand datasets" value={market.demand_datasets?.length ?? 0} />
      </div>

      <div className="badge-row">
        <button className="btn btn--small" type="button" onClick={runValidate} disabled={validating}>{validating ? 'Validating…' : 'Validate snapshot (POST /validate)'}</button>
      </div>
      {validateError ? <ErrorState error={validateError} title="Validation failed" /> : null}
      {validation ? (
        <div className="panel">
          <h2>Validation result</h2>
          <StatusBadge status={validation.valid ? 'valid' : 'ERROR'} />
          <p className="muted small">snapshot {validation.snapshot_id ?? '—'} · {validation.cross_check ?? 'no cross-check'}</p>
        </div>
      ) : null}

      <h2 className="section-title">Discount curves</h2>
      {market.discount_curves.map((curve) => <CurvePanel key={curve.curve_id} curve={curve} />)}

      <h2 className="section-title">Projection curves</h2>
      {market.projection_curves.map((binding) => (
        <CurvePanel key={binding.curve.curve_id} curve={binding.curve} extra={`index ${binding.index_name} · index day-count ${binding.index_day_count ?? '—'}`} />
      ))}

      <div className="panel">
        <h2>Historical fixings</h2>
        <div className="table-scroll">
          <table className="data-table">
            <thead><tr><th>Index</th><th>Fixing date</th><th className="num">Rate (annual decimal)</th></tr></thead>
            <tbody>{market.fixings.map((f, i) => <tr key={i}><td className="mono">{f.index_name}</td><td>{f.fixing_date}</td><td className="num raw">{f.rate}</td></tr>)}</tbody>
          </table>
        </div>
        <p className="muted small">OBSERVED historical fixings; FRN provenance OBSERVED vs PROJECTED shown per cash flow.</p>
      </div>
    </div>
  );
}

function CurvePanel({ curve, extra }: { curve: InterestRateCurve; extra?: string }) {
  const unit = CURVE_UNIT_LABELS[curve.value_type] ?? curve.value_type;
  const data = useMemo(
    () => curve.nodes.map((n) => ({ date: n.node_date, value: toChartNumber(n.value), raw: n.value })).sort((a, b) => a.date.localeCompare(b.date)),
    [curve],
  );
  const isRate = curve.value_type !== 'DISCOUNT_FACTOR';
  return (
    <div className="panel">
      <div className="panel-header-row">
        <h3 className="subsection mono">{curve.curve_id}</h3>
        <span className="muted small">{curve.currency} · as-of {curve.as_of_date}</span>
      </div>
      <div className="muted small" style={{ marginBottom: 8 }}>
        value type <strong>{curve.value_type}</strong> ({unit}) · day-count {curve.day_count} · compounding {curve.compounding}{curve.compounding_frequency ? `×${curve.compounding_frequency}` : ''} · interpolation {curve.interpolation} · extrapolation {curve.extrapolation}
        {curve.forward_tenor_months ? ` · forward tenor ${curve.forward_tenor_months}mo` : ''}{extra ? ` · ${extra}` : ''}
      </div>
      <div className="grid-2">
        <div className="chart-box chart-box--small">
          <ResponsiveContainer width="100%" height={200}>
            <LineChart data={data}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis dataKey="date" stroke="var(--text-dim)" fontSize="var(--type-note)" />
              <YAxis stroke="var(--text-dim)" fontSize="var(--type-note)" label={{ value: unit, angle: -90, position: 'insideLeft', fill: 'var(--text-dim)', fontSize: 'var(--type-note)' }} />
              <Tooltip contentStyle={{ background: 'var(--panel-2)', border: '1px solid var(--border)' }} />
              <Legend />
              <Line type="monotone" dataKey="value" name={unit} stroke={isRate ? 'var(--accent)' : 'var(--teal)'} dot={{ r: 3 }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <div className="table-scroll">
          <table className="data-table compact">
            <thead><tr><th>Node date</th><th className="num">{unit}</th></tr></thead>
            <tbody>{curve.nodes.map((n, i) => <tr key={i}><td>{n.node_date}</td><td className="num raw">{n.value}</td></tr>)}</tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
