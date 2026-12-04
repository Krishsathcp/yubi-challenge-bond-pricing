import { parseFinancialJson } from '../utils/decimal';
import { useMemo, useState } from 'react';
import { Download, Play } from 'lucide-react';
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from 'recharts';
import { postDemandArc, postDemandEvaluate, postDemandFit, postDemandPortfolio } from '../api/client';
import type {
  ArcElasticity,
  DemandEvaluationResponse,
  DemandFitResponse,
  DemandModelParameters,
  DemandObservation,
  DemandPortfolioResponse,
  DemandScenarioResult,
  DemandSeries,
  DemandSourceType,
  QuantityUnit,
} from '../api/types';
import { ErrorState } from '../components/ErrorState';
import { Field } from '../components/Field';
import { LoadingState } from '../components/LoadingState';
import { PageHeader } from '../components/PageHeader';
import { StatCard } from '../components/StatCard';
import { StatusBadge } from '../components/StatusBadge';
import { SyntheticBanner } from '../components/SyntheticBanner';
import { Tabs } from '../components/Tabs';
import { useWorkspace } from '../hooks/WorkspaceContext';
import { formatDecimalDisplay, isValidDecimalString, toChartNumber } from '../utils/decimal';
import { downloadCsv, downloadJson } from '../utils/download';
import { demandScenariosToCsv } from '../utils/exportData';

const SOURCE_TYPES: DemandSourceType[] = ['observed', 'simulated', 'synthetic', 'assumed'];
const QUANTITY_UNITS: QuantityUnit[] = ['BOND_UNITS', 'FACE_NOTIONAL'];
const PRICE_SHOCKS = ['-50', '-25', '-10', '0', '10', '25', '50', '100'];

export function DemandElasticityPage() {
  const ws = useWorkspace();
  const [tab, setTab] = useState('constant');
  return (
    <div className="page">
      <PageHeader
        title="Demand Elasticity"
        subtitle="Economic price elasticity of demand (POST /demand/*) — distinct from bond price-yield sensitivity. Fitted associations do not establish causality. Demand never alters theoretical bond fair value."
        badge={<span className="badge badge--neutral">constant · midpoint arc · log-log OLS · integrated scenarios</span>}
      />
      <SyntheticBanner provenance={ws.samples?.provenance ?? null} />
      <Tabs
        active={tab}
        onChange={setTab}
        items={[
          { id: 'constant', label: 'A · Constant elasticity', content: <ConstantElasticity /> },
          { id: 'arc', label: 'B · Midpoint arc elasticity', content: <ArcElasticitySection /> },
          { id: 'regression', label: 'C · Log-log regression', content: <LogLogRegression /> },
          { id: 'integrated', label: 'D · Integrated bond demand', content: <IntegratedDemand /> },
        ]}
      />
    </div>
  );
}

// ---------------------------------------------------------------- A
function ConstantElasticity() {
  const ws = useWorkspace();
  const templates = ws.samples?.demand_models ?? [];
  const [templateIdx, setTemplateIdx] = useState(0);
  const [baselinePrice, setBaselinePrice] = useState('100');
  const [baselineQuantity, setBaselineQuantity] = useState('8400');
  const [elasticity, setElasticity] = useState('-0.5');
  const [scenarioPrice, setScenarioPrice] = useState('110');
  const [result, setResult] = useState<DemandEvaluationResponse | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);

  // Seed editable fields from the chosen sample model.
  const template: DemandModelParameters | undefined = templates[templateIdx];
  const [scope, setScope] = useState<DemandModelParameters['scope'] | null>(null);
  const effectiveScope = scope ?? template?.scope ?? null;

  async function run() {
    if (!effectiveScope) return;
    if (!isValidDecimalString(scenarioPrice)) { setError(new Error('Scenario price must be a decimal string.')); return; }
    setLoading(true); setError(null);
    try {
      const model: DemandModelParameters = {
        scope: effectiveScope,
        baseline_price: baselinePrice.trim(),
        baseline_quantity: baselineQuantity.trim(),
        elasticity: elasticity.trim(),
      };
      const res = await postDemandEvaluate({ model, price: scenarioPrice.trim(), shocks: PRICE_SHOCKS });
      setResult(res);
    } catch (err) { setError(err); setResult(null); } finally { setLoading(false); }
  }

  // Demand curve from backend evaluations (base + scenario points).
  const curve = useMemo(() => {
    if (!result) return [];
    const pts = [{ price: toChartNumber(result.estimate.price) ?? 0, quantity: toChartNumber(result.estimate.quantity) ?? 0 }];
    for (const s of result.scenarios ?? []) {
      if (s.scenario) pts.push({ price: toChartNumber(s.scenario.price) ?? 0, quantity: toChartNumber(s.scenario.quantity) ?? 0 });
    }
    return pts.sort((a, b) => a.price - b.price);
  }, [result]);

  const baseQty = result ? toChartNumber(result.estimate.quantity) : null;
  const scenarioQty = result?.scenarios?.find((s) => Number(s.shock) === 0)?.scenario?.quantity;

  return (
    <div className="grid-2">
      <section className="panel">
        <h2>Constant elasticity</h2>
        <div className="form-grid">
          <Field label="Template scope" help="Sample model supplies scope provenance.">
            <select value={templateIdx} onChange={(e) => { setTemplateIdx(Number(e.target.value)); setScope(null); }}>
              {templates.map((m, i) => <option key={i} value={i}>{m.scope.bond_id} · {m.scope.source_type} · {m.scope.source_id}</option>)}
            </select>
          </Field>
          <Field label="Base price" unit={effectiveScope?.price_basis ?? 'CLEAN_PER_100'} help="Baseline price for the demand model; decimal string.">
            <input inputMode="decimal" value={baselinePrice} onChange={(e) => setBaselinePrice(e.target.value)} />
          </Field>
          <Field label="Base quantity" unit={effectiveScope?.quantity_unit ?? 'BOND_UNITS'} help="Baseline quantity; decimal string.">
            <input inputMode="decimal" value={baselineQuantity} onChange={(e) => setBaselineQuantity(e.target.value)} />
          </Field>
          <Field label="Elasticity coefficient" help="e.g. -0.5 inelastic, -2 elastic; sent as a string.">
            <input inputMode="decimal" value={elasticity} onChange={(e) => setElasticity(e.target.value)} />
          </Field>
          <Field label="Scenario price" help="Price to evaluate; decimal string.">
            <input inputMode="decimal" value={scenarioPrice} onChange={(e) => setScenarioPrice(e.target.value)} />
          </Field>
          {effectiveScope ? (
            <Field label="Source type" help="Provenance preserved in outputs.">
              <select value={effectiveScope.source_type} onChange={(e) => setScope({ ...effectiveScope, source_type: e.target.value as DemandSourceType })}>{SOURCE_TYPES.map((s) => <option key={s} value={s}>{s}</option>)}</select>
            </Field>
          ) : null}
          {effectiveScope ? (
            <Field label="Quantity unit">
              <select value={effectiveScope.quantity_unit} onChange={(e) => setScope({ ...effectiveScope, quantity_unit: e.target.value as QuantityUnit })}>{QUANTITY_UNITS.map((u) => <option key={u} value={u}>{u}</option>)}</select>
            </Field>
          ) : null}
        </div>
        <div className="form-actions"><button className="btn btn--primary" type="button" onClick={run} disabled={loading || !effectiveScope}><Play size={15} /> Evaluate</button></div>
        {loading ? <LoadingState label="Evaluating demand…" /> : null}
        {error ? <ErrorState error={error} title="Demand evaluation failed" /> : null}
      </section>

      <section className="panel">
        <h2>Result</h2>
        {result ? (
          <>
            <div className="stat-grid">
              <StatCard label="Predicted quantity" value={formatDecimalDisplay(result.estimate.quantity, 4)} hint={`${result.estimate.scope.quantity_unit} raw ${result.estimate.quantity}`} />
              <StatCard label="Demand change" value={scenarioQty && baseQty ? `${formatDecimalDisplay(scenarioQty, 4)} vs ${formatDecimalDisplay(String(baseQty), 4)}` : '—'} hint="scenario vs base" />
              <StatCard label="Elasticity classification" value={result.estimate.classification} />
              <StatCard label="Applied elasticity" value={formatDecimalDisplay(result.estimate.elasticity, 6)} hint={`derivative ${formatDecimalDisplay(result.estimate.derivative, 6)}`} />
              <StatCard label="Price" value={formatDecimalDisplay(result.estimate.price, 4)} hint={`${result.estimate.scope.currency} ${result.estimate.scope.price_basis ?? ''}`} />
              <StatCard label="Model type" value={result.estimate.model_type} />
            </div>
            <Provenance scope={result.estimate.scope} />
            <div className="chart-box" style={{ marginTop: 12 }}>
              <ResponsiveContainer width="100%" height={240}>
                <ScatterChart>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis type="number" dataKey="price" name="Price" stroke="var(--text-dim)" fontSize="var(--type-note)" />
                  <YAxis type="number" dataKey="quantity" name="Quantity" stroke="var(--text-dim)" fontSize="var(--type-note)" />
                  <Tooltip contentStyle={{ background: 'var(--panel-2)', border: '1px solid var(--border)' }} cursor={{ strokeDasharray: '3 3' }} />
                  <Scatter name="Demand curve (backend)" data={curve} fill="var(--accent)" line={{ stroke: 'var(--accent)' }} />
                </ScatterChart>
              </ResponsiveContainer>
            </div>
            <ScenarioList scenarios={result.scenarios ?? []} filename="constant-elasticity-scenarios" />
          </>
        ) : <p className="muted">Enter inputs and evaluate. Unavailable values are not shown as zero.</p>}
      </section>
    </div>
  );
}

// ---------------------------------------------------------------- B
function ArcElasticitySection() {
  const ws = useWorkspace();
  const seriesList = ws.samples?.demand_observations ?? [];
  const [seriesIdx, setSeriesIdx] = useState(0);
  const [firstId, setFirstId] = useState('');
  const [secondId, setSecondId] = useState('');
  const [result, setResult] = useState<ArcElasticity | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);

  const series: DemandSeries | undefined = seriesList[seriesIdx];
  const ids = series?.observations.map((o) => o.observation_id) ?? [];

  async function run() {
    if (!series) return;
    const f = firstId || ids[0] || '';
    const s = secondId || ids[1] || '';
    setLoading(true); setError(null);
    try {
      const res = await postDemandArc({ series, first_id: f, second_id: s });
      setResult(res);
    } catch (err) { setError(err); setResult(null); } finally { setLoading(false); }
  }

  return (
    <div className="grid-2">
      <section className="panel">
        <h2>Midpoint arc elasticity</h2>
        <div className="form-grid">
          <Field label="Series" help="Synthetic demand series from samples.">
            <select value={seriesIdx} onChange={(e) => { setSeriesIdx(Number(e.target.value)); setFirstId(''); setSecondId(''); }}>
              {seriesList.map((s, i) => <option key={i} value={i}>{s.scope.source_id} · {s.scope.bond_id}</option>)}
            </select>
          </Field>
          <Field label="First observation" help="ID within the series.">
            <select value={firstId || ids[0] || ''} onChange={(e) => setFirstId(e.target.value)}>{ids.map((id) => <option key={id} value={id}>{id}</option>)}</select>
          </Field>
          <Field label="Second observation" help="ID within the series.">
            <select value={secondId || ids[1] || ''} onChange={(e) => setSecondId(e.target.value)}>{ids.map((id) => <option key={id} value={id}>{id}</option>)}</select>
          </Field>
        </div>
        {series ? (
          <table className="data-table compact">
            <thead><tr><th>ID</th><th>Date</th><th className="num">Price</th><th className="num">Quantity</th></tr></thead>
            <tbody>{series.observations.map((o) => <tr key={o.observation_id}><td>{o.observation_id}</td><td>{o.observation_date}</td><td className="num raw">{o.price}</td><td className="num raw">{o.quantity}</td></tr>)}</tbody>
          </table>
        ) : null}
        <div className="form-actions"><button className="btn btn--primary" type="button" onClick={run} disabled={loading || !series}><Play size={15} /> Compute arc elasticity</button></div>
        {loading ? <LoadingState label="Computing…" /> : null}
        {error ? <ErrorState error={error} title="Arc elasticity failed" /> : null}
      </section>
      <section className="panel">
        <h2>Result</h2>
        {result ? (
          <>
            <div className="stat-grid">
              <StatCard label="Elasticity" value={formatDecimalDisplay(result.elasticity, 6)} hint={`raw ${result.elasticity}`} />
              <StatCard label="Quantity midpoint change" value={formatDecimalDisplay(result.quantity_midpoint_change, 6)} />
              <StatCard label="Price midpoint change" value={formatDecimalDisplay(result.price_midpoint_change, 6)} />
              <StatCard label="Observations" value={result.observation_ids.join(' → ')} />
            </div>
            <Provenance scope={result.scope} />
          </>
        ) : <p className="muted">Pick two observations in the same series.</p>}
      </section>
    </div>
  );
}

// ---------------------------------------------------------------- C
function LogLogRegression() {
  const ws = useWorkspace();
  const seriesList = ws.samples?.demand_observations ?? [];
  const [seriesIdx, setSeriesIdx] = useState(0);
  const [customMode, setCustomMode] = useState(false);
  const [customObs, setCustomObs] = useState<string>('[]');
  const [predictPrice, setPredictPrice] = useState('');
  const [result, setResult] = useState<DemandFitResponse | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);

  const synthetic: DemandSeries | undefined = seriesList[seriesIdx];

  async function run() {
    setLoading(true); setError(null);
    try {
      let series: DemandSeries;
      if (customMode) {
        const obs = parseFinancialJson(customObs, ['price', 'quantity']) as DemandObservation[];
        if (!Array.isArray(obs) || obs.length < 3) throw new Error('Custom observations require at least 3 entries.');
        series = {
          scope: {
            bond_id: 'CUSTOM', currency: 'USD', quantity_unit: 'BOND_UNITS', investor_segment: 'custom', regime: 'custom',
            source_type: 'observed', source_id: 'custom-input', price_basis: 'CLEAN_PER_100',
          },
          observations: obs,
        };
      } else if (synthetic) {
        series = synthetic;
      } else {
        throw new Error('No series available.');
      }
      const res = await postDemandFit({ series, predict_price: predictPrice.trim() === '' ? null : predictPrice.trim() });
      setResult(res);
    } catch (err) { setError(err); setResult(null); } finally { setLoading(false); }
  }

  const fit = result?.fit;
  const observedPoints = useMemo(() => {
    const obs = customMode ? [] : (synthetic?.observations ?? []);
    return obs.map((o) => ({ price: toChartNumber(o.price) ?? 0, observed: toChartNumber(o.quantity) ?? 0 })).sort((a, b) => a.price - b.price);
  }, [synthetic, customMode]);

  // Fitted curve reconstructed from backend intercept + elasticity for DISPLAY only.
  const chartData = useMemo(() => {
    if (!fit) return observedPoints.map((p) => ({ ...p, fitted: null as number | null }));
    const merged = observedPoints.map((p) => ({ ...p, fitted: fittedQuantity(p.price, fit.intercept, fit.elasticity) }));
    const rangeMin = toChartNumber(fit.price_range[0]) ?? 0;
    const rangeMax = toChartNumber(fit.price_range[1]) ?? 0;
    for (let i = 0; i <= 24; i++) {
      const price = rangeMin + ((rangeMax - rangeMin) * i) / 24;
      if (!merged.some((m) => Math.abs(m.price - price) < 1e-9)) merged.push({ price, observed: null as unknown as number, fitted: fittedQuantity(price, fit.intercept, fit.elasticity) });
    }
    return merged.sort((a, b) => a.price - b.price);
  }, [fit, observedPoints]);

  // Extrapolation check (display only): predict_price outside calibration range.
  const extrapolationWarning = useMemo(() => {
    if (!fit || predictPrice.trim() === '') return null;
    const p = toChartNumber(predictPrice.trim());
    if (p === null) return null;
    const lo = toChartNumber(fit.price_range[0]) ?? 0;
    const hi = toChartNumber(fit.price_range[1]) ?? 0;
    return p < lo || p > hi ? `Predict price ${predictPrice} is outside calibration range [${fit.price_range[0]}, ${fit.price_range[1]}]. Extrapolation — interpret with caution.` : null;
  }, [fit, predictPrice]);

  return (
    <div className="grid-2">
      <section className="panel">
        <h2>Log-log regression</h2>
        <p className="muted small">Centered binary64 OLS on log price / log quantity. Fitted association, not causality.</p>
        <div className="form-grid">
          <Field label="Synthetic series" help="Existing synthetic observation series.">
            <select value={seriesIdx} onChange={(e) => setSeriesIdx(Number(e.target.value))} disabled={customMode}>{seriesList.map((s, i) => <option key={i} value={i}>{s.scope.source_id} · n={s.observations.length}</option>)}</select>
          </Field>
          <Field label="Custom observations" help="Enter raw JSON array of {observation_id, observation_date, price, quantity} (≥3, positive quantities; decimal strings).">
            <select value={customMode ? 'custom' : 'synthetic'} onChange={(e) => setCustomMode(e.target.value === 'custom')}>
              <option value="synthetic">synthetic series</option>
              <option value="custom">custom observations</option>
            </select>
          </Field>
          <Field label="Predict price" help="Optional target price for prediction; extrapolation warned.">
            <input inputMode="decimal" value={predictPrice} onChange={(e) => setPredictPrice(e.target.value)} placeholder="optional" />
          </Field>
        </div>
        {customMode ? (
          <textarea className="json-editor" rows={8} value={customObs} onChange={(e) => setCustomObs(e.target.value)}
            placeholder='[{"observation_id":"A","observation_date":"2026-06-01","price":"100","quantity":"8400"}, ...]' />
        ) : null}
        <div className="form-actions"><button className="btn btn--primary" type="button" onClick={run} disabled={loading}><Play size={15} /> Fit log-log</button></div>
        {loading ? <LoadingState label="Fitting OLS…" /> : null}
        {error ? <ErrorState error={error} title="Fit failed" /> : null}
      </section>

      <section className="panel">
        <h2>Fitted elasticity</h2>
        {fit ? (
          <>
            <div className="stat-grid">
              <StatCard label="Fitted elasticity" value={fit.elasticity.toFixed(6)} hint="binary64 slope" />
              <StatCard label="Intercept" value={fit.intercept.toFixed(6)} hint={`log-space · relative ${fit.relative_log_intercept.toFixed(6)}`} />
              <StatCard label="R-squared" value={fit.r_squared === null || fit.r_squared === undefined ? <span className="muted">unavailable</span> : fit.r_squared.toFixed(6)} />
              <StatCard label="Coefficient std error" value={fit.elasticity_standard_error === null || fit.elasticity_standard_error === undefined ? <span className="muted">unavailable</span> : fit.elasticity_standard_error.toFixed(6)} hint={fit.numerical_policy} />
              <StatCard label="Sample size" value={fit.sample_size} />
              <StatCard label="Calibration range (price)" value={`${fit.price_range[0]} … ${fit.price_range[1]}`} hint={`${fit.scope.price_basis ?? ''} ${fit.scope.currency}`} />
              <StatCard label="Calibration range (quantity)" value={`${fit.quantity_range[0]} … ${fit.quantity_range[1]}`} hint={fit.scope.quantity_unit} />
              <StatCard label="Latest observation" value={fit.latest_observation_date} />
              <StatCard label="Residual std error" value={fit.residual_standard_error.toFixed(6)} hint={`RSS ${fit.residual_sum_squares.toFixed(6)}`} />
            </div>
            {extrapolationWarning ? <div className="state-block state-block--warn" role="alert">{extrapolationWarning}</div> : null}
            <Provenance scope={fit.scope} />
            {fit.diagnostics.length > 0 ? <ul className="diagnostics">{fit.diagnostics.map((d, i) => <li key={i}>{d}</li>)}</ul> : null}
            <div className="chart-box" style={{ marginTop: 12 }}>
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="price" stroke="var(--text-dim)" fontSize="var(--type-note)" />
                  <YAxis stroke="var(--text-dim)" fontSize="var(--type-note)" />
                  <Tooltip contentStyle={{ background: 'var(--panel-2)', border: '1px solid var(--border)' }} />
                  <Legend />
                  <Line type="monotone" dataKey="fitted" name="Fitted (from backend coefs)" stroke="var(--accent)" dot={false} />
                  <Line type="monotone" dataKey="observed" name="Observed" stroke="var(--teal)" dot={{ r: 3 }} strokeWidth={0} />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <p className="muted small">Fitted curve reconstructed from backend intercept + elasticity for display; elasticity, intercept, R² and SE are backend values.</p>
            {result?.prediction ? (
              <div className="stat-card"><div className="stat-label">Prediction at price {result.prediction.price}</div><div className="stat-value">{formatDecimalDisplay(result.prediction.quantity, 4)}</div><div className="stat-hint">{result.prediction.scope.quantity_unit}</div></div>
            ) : null}
            <button className="btn btn--small" type="button" onClick={() => downloadJson('demand-fit.json', result)}><Download size={14} /> JSON</button>
          </>
        ) : <p className="muted">Fit a series. Unavailable metrics are not shown as zero.</p>}
      </section>
    </div>
  );
}

function fittedQuantity(price: number, intercept: number, elasticity: number): number | null {
  if (price <= 0) return null;
  const q = Math.exp(intercept + elasticity * Math.log(price));
  return Number.isFinite(q) ? q : null;
}

// ---------------------------------------------------------------- D
function IntegratedDemand() {
  const ws = useWorkspace();
  const [result, setResult] = useState<DemandPortfolioResponse | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);
  const [selectedShock, setSelectedShock] = useState('100');
  const [rateShocks, setRateShocks] = useState<string[]>(['-100', '0', '100']);
  const bondId = ws.selectedBond?.bond_id ?? ws.bonds[0]?.bond_id ?? '';

  async function run() {
    setLoading(true); setError(null);
    try {
      const selected = ws.selectedBond ? [ws.selectedBond] : ws.bonds.slice(0, 1);
      const selectedIds = new Set(selected.map((b) => b.bond_id));
      // Only send models referencing bonds in this request; others -> NO_MODEL.
      const scopedModels = (ws.samples?.demand_models ?? []).filter((m) => selectedIds.has(m.scope.bond_id));
      const res = await postDemandPortfolio({
        bonds: selected,
        market: ws.market,
        context: ws.context,
        models: scopedModels,
        observations: ws.samples?.demand_observations ?? null,
        yield_day_count: 'ACT/365F',
        yield_compounding: 'PERIODIC',
        compounding_frequency: 2,
        rate_shocks_bps: rateShocks,
      });
      setResult(res);
    } catch (err) { setError(err); setResult(null); } finally { setLoading(false); }
  }

  const view = result?.bonds[0];
  const rateRows = view?.rate_scenarios ?? [];
  const chosen = rateRows.find((s) => Number(s.shock) === Number(selectedShock) && s.shock_type === 'YIELD') ?? rateRows.find((s) => Number(s.shock) === Number(selectedShock)) ?? null;
  const baseClean = view?.pricing.clean_per_100 ?? null;
  const shockedClean = chosen?.scenario?.price ?? null;

  return (
    <div className="page">
      <section className="panel">
        <h2>Integrated bond demand scenarios</h2>
        <p className="muted small">
          POST /demand/portfolio. Bond fair value is repriced by the engine; demand is modeled separately. <strong>Demand never changes theoretical bond fair value.</strong>
          Base = model at current price; shocked = model at shocked repriced price. Status AVAILABLE when a compatible model exists, else NO_MODEL (price still returned).
        </p>
        <div className="form-grid">
          <Field label="Selected bond"><select value={bondId} onChange={(e) => ws.setSelectedBondId(e.target.value)}>{ws.bonds.map((b) => <option key={b.bond_id} value={b.bond_id}>{b.bond_id}</option>)}</select></Field>
          <Field label="Rate shocks (bps)" help="Comma-separated; run separate yield and discount-only scenarios, then re-evaluate demand.">
            <input value={rateShocks.join(',')} onChange={(e) => setRateShocks(e.target.value.split(',').map((s) => s.trim()).filter(Boolean))} />
          </Field>
          <Field label="Highlight shock" unit="bps"><input inputMode="decimal" value={selectedShock} onChange={(e) => setSelectedShock(e.target.value)} /></Field>
        </div>
        <div className="form-actions"><button className="btn btn--primary" type="button" onClick={run} disabled={loading}><Play size={15} /> Evaluate integrated demand</button></div>
        {loading ? <LoadingState label="Pricing & evaluating demand…" /> : null}
        {error ? <ErrorState error={error} title="Integrated demand failed" /> : null}
      </section>

      {view ? (
        <>
          <div className="stat-grid">
            <StatCard label="Selected bond" value={view.pricing.bond_id} hint={`${view.pricing.bond_type} · ${view.pricing.currency}`} />
            <StatCard label="Status" value={<StatusBadge status={view.status} />} />
            <StatCard label="Base clean price /100" value={baseClean ?? '—'} />
            <StatCard label="Shocked clean price /100" value={shockedClean ?? <span className="muted">unavailable</span>} hint={`at +${selectedShock} bps`} />
            <StatCard label="Base modeled demand" value={view.estimate ? view.estimate.quantity : <span className="muted">no model</span>} hint={view.estimate?.scope.quantity_unit} />
            <StatCard label="Shocked modeled demand" value={chosen?.scenario ? chosen.scenario.quantity : <span className="muted">unavailable</span>} />
            <StatCard label="Demand % change" value={chosen?.percentage_quantity_change ? `${formatDecimalDisplay(chosen.percentage_quantity_change, 4)}%` : <span className="muted">unavailable</span>} />
            <StatCard label="Base price (model)" value={view.estimate?.price ?? <span className="muted">no model</span>} />
          </div>
          {view.estimate ? <Provenance scope={view.estimate.scope} /> : <p className="muted small">No compatible demand model → NO_MODEL; pricing still returned. Unavailable estimate shown separately from measured zero.</p>}
          {view.diagnostics.length > 0 ? <ul className="diagnostics">{view.diagnostics.map((d, i) => <li key={i}>{d}</li>)}</ul> : null}
          {view.rate_assumption ? <p className="muted small">{view.rate_assumption}</p> : null}

          <div className="panel">
            <div className="panel-header-row">
              <h3 className="subsection">Rate-driven demand scenarios</h3>
              <button className="btn btn--small" type="button" onClick={() => downloadCsv(`${view.pricing.bond_id}-demand-rate-scenarios.csv`, demandScenariosToCsv(rateRows))}><Download size={14} /> CSV</button>
            </div>
            <ScenarioList scenarios={rateRows} filename={`${view.pricing.bond_id}-rate-demand`} />
          </div>
        </>
      ) : null}
    </div>
  );
}

function Provenance({ scope }: { scope: DemandModelParameters['scope'] }) {
  return (
    <div className="provenance">
      <span className="muted small">Provenance:</span>
      <StatusBadge status={scope.source_type} />
      <span className="mono small">source {scope.source_id}</span>
      <span className="muted small">· {scope.currency} · {scope.price_basis ?? 'CLEAN_PER_100'} · {scope.quantity_unit} · segment {scope.investor_segment} · regime {scope.regime} · bond {scope.bond_id}</span>
    </div>
  );
}

function ScenarioList({ scenarios, filename }: { scenarios: DemandScenarioResult[] | null | undefined; filename: string }) {
  const rows = (scenarios ?? []).filter(Boolean);
  if (rows.length === 0) return null;
  return (
    <div className="table-scroll" style={{ marginTop: 12 }}>
      <div className="panel-header-row"><span className="muted small">{rows.length} scenario rows</span><button className="btn btn--small" type="button" onClick={() => downloadCsv(`${filename}.csv`, demandScenariosToCsv(rows))}><Download size={14} /> CSV</button></div>
      <table className="data-table compact">
        <thead><tr><th>Shock type</th><th className="num">Shock</th><th className="num">Base price</th><th className="num">Base qty</th><th className="num">Scenario price</th><th className="num">Scenario qty</th><th className="num">Δ qty %</th><th className="num">Δ price %</th></tr></thead>
        <tbody>
          {rows.map((s, i) => (
            <tr key={i}>
              <td>{s.shock_type}</td><td className="num raw">{s.shock}</td>
              <td className="num raw">{s.base.price}</td><td className="num raw">{s.base.quantity}</td>
              <td className="num raw">{s.scenario?.price ?? '—'}</td><td className="num raw">{s.scenario?.quantity ?? '—'}</td>
              <td className="num raw">{s.percentage_quantity_change ?? '—'}</td><td className="num raw">{s.percentage_price_change ?? '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
