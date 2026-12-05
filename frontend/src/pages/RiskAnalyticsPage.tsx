import { useMemo, useState } from 'react';
import { Download, Play } from 'lucide-react';
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { postScenarios } from '../api/client';
import type { AnalyticsResponse, CompoundingConvention, DayCountConvention } from '../api/types';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { Field } from '../components/Field';
import { LoadingState } from '../components/LoadingState';
import { PageHeader } from '../components/PageHeader';
import { StatCard } from '../components/StatCard';
import { StatusBadge } from '../components/StatusBadge';
import { SyntheticBanner } from '../components/SyntheticBanner';
import { useCalculation } from '../hooks/useCalculation';
import { useWorkspace } from '../hooks/WorkspaceContext';
import { formatDecimalDisplay, formatMoney, formatRateAsPercent, toChartNumber } from '../utils/decimal';
import { downloadCsv, downloadJson } from '../utils/download';
import { bondFeedback, ICMA_YIELD_HELP, marketIssue, yieldIssue } from '../utils/compatibility';
import { scenariosToCsv } from '../utils/exportData';

const SUGGESTED_SHOCKS = ['-200', '-100', '-50', '-25', '0', '25', '50', '100', '200'];
const COMPOUNDING: CompoundingConvention[] = ['SIMPLE', 'PERIODIC', 'CONTINUOUS'];
const YIELD_DAY_COUNTS: DayCountConvention[] = ['ACT/360', 'ACT/365F', 'ACT/ACT ISDA', 'ACT/ACT ICMA', '30U/360', '30E/360'];

function Metric({ label, value, hint, unavailable }: { label: string; value: string; hint?: string; unavailable?: boolean }) {
  return <StatCard label={label} value={unavailable ? <span className="muted">unavailable</span> : value} hint={hint} />;
}

export function RiskAnalyticsPage() {
  const ws = useWorkspace();
  const [yieldDayCount, setYieldDayCount] = useState<DayCountConvention>('ACT/365F');
  const [yieldCompounding, setYieldCompounding] = useState<CompoundingConvention>('PERIODIC');
  const [compoundingFrequency, setCompoundingFrequency] = useState('2');
  const [shocks, setShocks] = useState<string[]>(['-100', '-50', '-25', '0', '25', '50', '100']);
  const bond = ws.selectedBond;
  const input = useMemo(() => ({ bond, market: ws.market, context: ws.context, yieldDayCount, yieldCompounding, compoundingFrequency, shocks }),
    [bond, ws.market, ws.context, yieldDayCount, yieldCompounding, compoundingFrequency, shocks]);
  const { result, error, loading, calculate } = useCalculation<AnalyticsResponse>(input);
  const r = result?.result;
  const yr = r?.yield_risk ?? null;
  const implied = r?.implied_yield;

  const inputIssue = marketIssue(ws.market, ws.context) ?? yieldIssue(yieldDayCount, yieldCompounding, compoundingFrequency)
    ?? (bond ? bondFeedback(bond, ws.context)[0]?.message : null);

  async function run() {
    if (!bond || !ws.context || inputIssue || loading) return;
    await calculate((signal) => postScenarios({
        bond,
        market: ws.market,
        context: ws.context,
        yield_day_count: yieldDayCount,
        yield_compounding: yieldCompounding,
        compounding_frequency: yieldCompounding === 'PERIODIC' ? Number(compoundingFrequency) : null,
        shocks_bps: shocks,
    }, { signal }));
  }

  function toggleShock(s: string) {
    setShocks((cur) => (cur.includes(s) ? cur.filter((x) => x !== s) : [...cur, s].sort((a, b) => Number(a) - Number(b))));
  }

  const chartData = useMemo(() => {
    const y = (r?.yield_scenarios ?? []).map((s) => ({
      shock: Number(s.shock_bps), kind: 'yield' as const,
      dirty: toChartNumber(s.dirty_price), duration: toChartNumber(s.duration_price), durationConvexity: toChartNumber(s.duration_convexity_price),
    }));
    return y.sort((a, b) => a.shock - b.shock);
  }, [r]);

  const curveChartData = useMemo(() => {
    return (r?.curve_risk.scenarios ?? []).map((s) => ({ shock: Number(s.shock_bps), dirty: toChartNumber(s.dirty_price) })).sort((a, b) => a.shock - b.shock);
  }, [r]);

  const cur = r?.base_price.currency ?? bond?.currency ?? '';

  return (
    <div className="page">
      <PageHeader
        title="Risk Analytics"
        subtitle="Implied yield, duration, convexity, DV01, curve PV01 and exact scenario repricing via POST /scenarios. Generic time-based yield convention; frozen-cash-flow FRN sensitivity."
        badge={<span className="badge badge--neutral">NOT street-yield · NOT projection-sensitive FRN</span>}
        actions={
          <select value={bond?.bond_id ?? ''} onChange={(e) => ws.setSelectedBondId(e.target.value)} aria-label="Select bond">
            {ws.bonds.map((b) => <option key={b.bond_id} value={b.bond_id}>{b.bond_id}</option>)}
          </select>
        }
      />
      <SyntheticBanner provenance={ws.provenance} />

      <section className="panel">
        <h2>Yield conventions & shocks</h2>
        <div className="form-grid">
          <Field label="Yield day-count" help={ICMA_YIELD_HELP}><select value={yieldDayCount} onChange={(e) => setYieldDayCount(e.target.value as DayCountConvention)}>{YIELD_DAY_COUNTS.map((d) => <option key={d} value={d} disabled={d === 'ACT/ACT ICMA'}>{d}</option>)}</select></Field>
          <Field label="Yield compounding" help="Generic time-based; not street-yield."><select value={yieldCompounding} onChange={(e) => setYieldCompounding(e.target.value as CompoundingConvention)}>{COMPOUNDING.map((c) => <option key={c} value={c}>{c}</option>)}</select></Field>
          {yieldCompounding === 'PERIODIC' ? <Field label="Compounding frequency" unit="per year"><input type="number" min={1} max={12} value={compoundingFrequency} onChange={(e) => setCompoundingFrequency(e.target.value)} /></Field> : null}
        </div>
        <div className="shock-chips" role="group" aria-label="Shock sizes in basis points">
          {SUGGESTED_SHOCKS.map((s) => (
            <button key={s} type="button" className={`chip ${shocks.includes(s) ? 'chip--active' : ''}`} onClick={() => toggleShock(s)}>{Number(s) > 0 ? `+${s}` : s} bps</button>
          ))}
        </div>
        <p className="muted small">1 bp = 0.01%; ±100 bps = ±1 percentage point. Curve shocks are discount-only; FRN coupons are frozen.</p>
        {inputIssue ? <p className="field-error">{inputIssue}</p> : null}
        <div className="form-actions"><button className="btn btn--primary" type="button" onClick={run} disabled={loading || !bond || !ws.context || !!inputIssue}><Play size={15} /> {loading ? 'Computing…' : 'Compute risk'}</button></div>
      </section>

      {loading ? <LoadingState label="Solving implied yield & repricing scenarios…" /> : null}
      {error ? <ErrorState error={error} title="Analytics failed" onRetry={run} /> : null}

      {r ? (
        <>
          <div className="panel">
            <div className="panel-header-row">
              <h2>Yield & risk metrics</h2>
              <div className="badge-row">
                <StatusBadge status={implied?.status ?? 'UNKNOWN'} />
                <span className="muted small">assumption: {result?.yield_assumption}</span>
              </div>
            </div>
            <div className="stat-grid">
              <Metric label="Implied yield (annual)" value={formatRateAsPercent(implied?.annual_yield)} hint={`${implied?.annual_yield ?? '—'} raw · ${r.yield_day_count} · ${r.yield_compounding}${r.compounding_frequency ? `×${r.compounding_frequency}` : ''}`} unavailable={!implied?.annual_yield} />
              <Metric label="Current yield" value={formatRateAsPercent(r.current_yield)} hint={r.current_yield ?? 'unavailable'} unavailable={!r.current_yield} />
              <Metric label="Macaulay-style duration" value={formatMoney(yr?.macaulay_duration)} hint="years" unavailable={!yr?.macaulay_duration} />
              <Metric label="Yield duration" value={formatMoney(yr?.yield_duration)} hint="years (modified-style)" unavailable={!yr?.yield_duration} />
              <Metric label="Convexity" value={formatMoney(yr?.convexity)} hint="1/years²" unavailable={!yr?.convexity} />
              <Metric label="Analytical DV01" value={formatMoney(yr?.dv01_analytic)} hint={`${cur} per 1bp · ${formatMoney(yr?.dv01_analytic_per_100)}/100`} unavailable={!yr?.dv01_analytic} />
              <Metric label="Central DV01" value={formatMoney(yr?.dv01_central)} hint={`${cur} per 1bp · ${formatMoney(yr?.dv01_central_per_100)}/100`} unavailable={!yr?.dv01_central} />
              <Metric label="Curve PV01" value={formatMoney(r.curve_risk.pv01)} hint={`${cur} per 1bp · ${formatMoney(r.curve_risk.pv01_per_100)}/100`} unavailable={!r.curve_risk.pv01} />
              <Metric label="Dirty base" value={formatMoney(r.base_price.dirty_monetary_price)} hint={`${cur} · ${formatMoney(r.base_price.dirty_per_100)}/100`} />
            </div>
            <div className="solver-detail">
              <span>Solver status <strong>{implied?.status}</strong></span>
              <span>Iterations <strong>{implied?.iterations ?? '—'}</strong></span>
              <span>Bracket expansions <strong>{implied?.bracket_expansions ?? '—'}</strong></span>
              <span>Residual per 100 <strong className="mono">{implied?.residual_per_100 ?? '—'}</strong></span>
              <span>Target dirty per 100 <strong className="mono">{implied?.target_dirty_per_100 ?? '—'}</strong></span>
              <span>Max iterations <strong>{implied?.request.max_iterations ?? '—'}</strong></span>
            </div>
            {(r.diagnostics.length > 0 || yr?.diagnostics.length || r.curve_risk.diagnostics?.length) ? (
              <ul className="diagnostics">
                {[...r.diagnostics, ...(yr?.diagnostics ?? []), ...(r.curve_risk.diagnostics ?? [])].map((d, i) => <li key={i}>{d}</li>)}
              </ul>
            ) : <p className="muted small">No diagnostics returned.</p>}
            <p className="muted small">
              Curve risk basis {r.curve_risk.shock_basis} · {r.curve_risk.assumption}
              {r.base_price.bond_type === 'FLOATING_RATE' ? ' · FRN: snapshot/projected coupons held fixed under shocks (no projection-sensitive FRN risk).' : ''}
            </p>
          </div>

          <div className="grid-2">
            <div className="panel">
              <h2>Yield-shock repricing</h2>
              <div className="chart-box">
                <ResponsiveContainer width="100%" height={300}>
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="shock" stroke="var(--text-dim)" fontSize="var(--type-note)" label={{ value: 'shock (bps)', position: 'insideBottom', offset: -2, fill: 'var(--text-dim)', fontSize: 'var(--type-note)' }} />
                    <YAxis stroke="var(--text-dim)" fontSize="var(--type-note)" domain={['auto', 'auto']} />
                    <Tooltip contentStyle={{ background: 'var(--panel-2)', border: '1px solid var(--border)' }} />
                    <Legend />
                    <Line type="monotone" dataKey="dirty" name={`Dirty (${cur})`} stroke="var(--accent)" dot={false} />
                    <Line type="monotone" dataKey="duration" name="Duration approx" stroke="var(--teal)" dot={false} strokeDasharray="4 2" />
                    <Line type="monotone" dataKey="durationConvexity" name="Duration+convexity approx" stroke="var(--warn)" dot={false} strokeDasharray="2 2" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="panel">
              <h2>Curve-shock repricing (discount-only)</h2>
              <div className="chart-box">
                <ResponsiveContainer width="100%" height={300}>
                  <LineChart data={curveChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="shock" stroke="var(--text-dim)" fontSize="var(--type-note)" />
                    <YAxis stroke="var(--text-dim)" fontSize="var(--type-note)" domain={['auto', 'auto']} />
                    <Tooltip contentStyle={{ background: 'var(--panel-2)', border: '1px solid var(--border)' }} />
                    <Line type="monotone" dataKey="dirty" name={`Dirty (${cur})`} stroke="var(--teal)" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <ScenarioTable title="Exact yield scenarios" scenarios={r.yield_scenarios} cur={cur} filename="yield-scenarios" />
          <ScenarioTable title="Curve scenarios (discount-only)" scenarios={r.curve_risk.scenarios} cur={cur} filename="curve-scenarios" />

          <div className="badge-row">
            <button className="btn btn--small" type="button" onClick={() => downloadJson(`${r.base_price.bond_id}-risk.json`, result)}><Download size={14} /> JSON</button>
            <button className="btn btn--small" type="button" onClick={() => downloadCsv(`${r.base_price.bond_id}-yield-scenarios.csv`, scenariosToCsv(r.yield_scenarios, 'YIELD'))}><Download size={14} /> CSV scenarios</button>
          </div>
        </>
      ) : null}

      {!loading && !error && !r ? <EmptyState title="No analytics yet" detail="Pick a bond, set conventions and shocks, then compute risk." /> : null}
    </div>
  );
}

function ScenarioTable({ title, scenarios, cur, filename }: { title: string; scenarios: AnalyticsResponse['result']['yield_scenarios']; cur: string; filename: string }) {
  return (
    <div className="panel">
      <div className="panel-header-row">
        <h2>{title}</h2>
        <button className="btn btn--small" type="button" onClick={() => downloadCsv(`${filename}.csv`, scenariosToCsv(scenarios, title))}><Download size={14} /> CSV</button>
      </div>
      <div className="table-scroll">
        <table className="data-table">
          <thead>
            <tr>
              <th className="num">Shock (bps)</th><th className="num">Dirty</th><th className="num">Clean</th>
              <th className="num">Δ monetary ({cur})</th><th className="num">Δ %</th>
              <th className="num">Duration approx</th><th className="num">Dur+conv approx</th><th className="num">Approx error</th><th>Error</th>
            </tr>
          </thead>
          <tbody>
            {scenarios.map((s, i) => (
              <tr key={i}>
                <td className="num raw">{s.shock_bps}</td>
                <td className="num raw" title={s.dirty_price ?? ''}>{s.dirty_price ? formatDecimalDisplay(s.dirty_price, 6) : '—'}</td>
                <td className="num raw" title={s.clean_price ?? ''}>{s.clean_price ? formatDecimalDisplay(s.clean_price, 6) : '—'}</td>
                <td className="num raw" title={s.monetary_change ?? ''}>{s.monetary_change ?? '—'}</td>
                <td className="num raw" title={s.percentage_change ?? ''}>{s.percentage_change ? `${formatDecimalDisplay(s.percentage_change, 6)}%` : '—'}</td>
                <td className="num raw" title={s.duration_price ?? ''}>{s.duration_price ? formatDecimalDisplay(s.duration_price, 6) : '—'}</td>
                <td className="num raw" title={s.duration_convexity_price ?? ''}>{s.duration_convexity_price ? formatDecimalDisplay(s.duration_convexity_price, 6) : '—'}</td>
                <td className="num raw" title={s.approximation_error ?? ''}>{s.approximation_error ?? '—'}</td>
                <td className="error-cell small">{s.error ?? ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
