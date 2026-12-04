import { useEffect, useMemo, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Link } from 'react-router-dom';
import { ArrowRight, RefreshCw } from 'lucide-react';
import { getCapabilities, getHealth, postBatch } from '../api/client';
import type { BatchResponse, CapabilitiesResponse, HealthResponse } from '../api/types';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { LoadingState } from '../components/LoadingState';
import { PageHeader } from '../components/PageHeader';
import { StatCard } from '../components/StatCard';
import { StatusBadge } from '../components/StatusBadge';
import { SyntheticBanner } from '../components/SyntheticBanner';
import { useWorkspace } from '../hooks/WorkspaceContext';
import { formatMoney, toChartNumber } from '../utils/decimal';

const PALETTE = ['#4f8cff', '#2dd4bf', '#f5a524', '#a78bfa', '#f87171', '#34d399'];

export function OverviewPage() {
  const ws = useWorkspace();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [capabilities, setCapabilities] = useState<CapabilitiesResponse | null>(null);
  const [batch, setBatch] = useState<BatchResponse | null>(null);
  const [batchError, setBatchError] = useState<unknown>(null);
  const [pricing, setPricing] = useState(false);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    getHealth({ signal: controller.signal }).then((h) => { if (active) setHealth(h); }).catch(() => undefined);
    getCapabilities({ signal: controller.signal }).then((c) => { if (active) setCapabilities(c); }).catch(() => undefined);
    return () => { active = false; controller.abort(); };
  }, [nonce]);

  // Price the full sample portfolio on the backend once samples are available.
  useEffect(() => {
    if (!ws.samples || !ws.market || !ws.context) return;
    const controller = new AbortController();
    let active = true;
    setPricing(true);
    setBatchError(null);
    postBatch(
      { bonds: ws.samples.bonds, market: ws.samples.market, context: ws.context, mode: 'auto', include_details: false },
      { signal: controller.signal },
    )
      .then((b) => { if (active) setBatch(b); })
      .catch((err: unknown) => { if (active) { setBatchError(err); setBatch(null); } })
      .finally(() => { if (active) setPricing(false); });
    return () => { active = false; controller.abort(); };
  }, [ws.samples, ws.market, ws.context, nonce]);

  const bonds = useMemo(() => ws.samples?.bonds ?? [], [ws.samples]);

  const typeDist = useMemo(() => countBy(bonds.map((b) => b.bond_type)), [bonds]);
  const currencyDist = useMemo(() => countBy(bonds.map((b) => b.currency)), [bonds]);
  const statusDist = useMemo(() => countBy((batch?.rows ?? []).map((r) => r.price?.status ?? 'ERROR')), [batch]);
  const maturityDist = useMemo(() => {
    const counts = new Map<string, number>();
    for (const b of bonds) {
      const year = b.maturity_date.slice(0, 4);
      counts.set(year, (counts.get(year) ?? 0) + 1);
    }
    return Array.from(counts.entries()).sort().map(([year, count]) => ({ year, count }));
  }, [bonds]);

  const priceByInstrument = useMemo(
    () => (batch?.rows ?? [])
      .filter((r) => r.price)
      .map((r) => ({ id: r.bond_id ?? `#${r.index}`, clean: r.price!.clean_per_100, cleanNum: toChartNumber(r.price!.clean_per_100) ?? 0, currency: r.price!.currency })),
    [batch],
  );

  const eligibleTotal = (batch?.rows ?? []).reduce((acc, r) => acc + (r.price?.eligible_cash_flow_count ?? 0), 0);

  return (
    <div className="page">
      <PageHeader
        title="Overview"
        subtitle="Synthetic sample portfolio priced on the verified FastAPI backend. No live market data, no FX conversion."
        actions={<button className="btn btn--small" type="button" onClick={() => setNonce((n) => n + 1)}><RefreshCw size={14} /> Refresh</button>}
      />
      <SyntheticBanner provenance={ws.provenance} />

      <div className="stat-grid">
        <StatCard label="Instruments" value={bonds.length} hint="synthetic sample bonds" />
        <StatCard label="Eligible cash flows" value={eligibleTotal} hint="sum across portfolio" />
        <StatCard label="Pricing status" value={<div className="badge-row">{statusDist.map((d) => <span key={d.key}><StatusBadge status={d.key} /> {d.count}</span>)}</div>} />
        <StatCard label="Market snapshot" value={ws.market?.snapshot_id ?? '—'} hint={ws.market?.as_of_date ?? ''} />
        <StatCard label="Valuation date" value={ws.context?.valuation_date ?? '—'} />
        <StatCard label="Settlement date" value={ws.context?.settlement_date ?? '—'} />
        <StatCard label="Backend" value={<StatusBadge status={health ? 'connected' : 'connecting'} />} hint={health ? `${health.package_name} v${health.version}` : ''} />
        <StatCard label="Succeeded / failed" value={batch ? `${batch.succeeded_positions} / ${batch.failed_positions}` : '—'} hint={batch ? `mode ${batch.requested_mode}` : ''} />
      </div>

      {capabilities ? (
        <p className="muted small">
          Engine phase {capabilities.phase} · limits: {capabilities.prototype_limits.max_portfolio_bonds} positions · {capabilities.prototype_limits.max_request_body_bytes} bytes body · {capabilities.prototype_limits.max_concurrent_cpu_jobs} concurrent slots.
        </p>
      ) : null}

      {ws.samplesError ? <ErrorState error={ws.samplesError} title="Could not load samples" onRetry={ws.reloadSamples} /> : null}
      {batchError ? <ErrorState error={batchError} title="Portfolio pricing failed" onRetry={() => setNonce((n) => n + 1)} /> : null}

      <div className="grid-2">
        <div className="panel">
          <h2>Instrument type by count</h2>
          <div className="chart-box chart-box--small">
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie data={typeDist.map((d) => ({ name: d.key, value: d.count }))} dataKey="value" nameKey="name" innerRadius={45} outerRadius={80} paddingAngle={2}>
                  {typeDist.map((_, i) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} />)}
                </Pie>
                <Tooltip contentStyle={{ background: 'var(--panel-2)', border: '1px solid var(--border)' }} />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="panel">
          <h2>Currency by count</h2>
          <div className="chart-box chart-box--small">
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={currencyDist.map((d) => ({ name: d.key, count: d.count }))}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="name" stroke="var(--text-dim)" fontSize="var(--type-note)" />
                <YAxis allowDecimals={false} stroke="var(--text-dim)" fontSize="var(--type-note)" />
                <Tooltip contentStyle={{ background: 'var(--panel-2)', border: '1px solid var(--border)' }} />
                <Bar dataKey="count" fill="var(--accent)" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="panel">
          <h2>Clean price per 100 by instrument</h2>
          <p className="muted small">Price per 100 face value; currencies not summed. Values converted to numbers for pixels only.</p>
          <div className="chart-box chart-box--small">
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={priceByInstrument}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="id" stroke="var(--text-dim)" fontSize="var(--type-note)" minTickGap={14} angle={-30} textAnchor="end" height={96} />
                <YAxis stroke="var(--text-dim)" fontSize="var(--type-note)" />
                <Tooltip contentStyle={{ background: 'var(--panel-2)', border: '1px solid var(--border)' }} formatter={(v: number, _n, p) => [String(p?.payload?.clean ?? v), `clean/100 ${p?.payload?.currency ?? ''}`]} />
                <Bar dataKey="cleanNum" fill="var(--teal)" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="panel">
          <h2>Maturity distribution</h2>
          <div className="chart-box chart-box--small">
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={maturityDist}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="year" stroke="var(--text-dim)" fontSize="var(--type-note)" />
                <YAxis allowDecimals={false} stroke="var(--text-dim)" fontSize="var(--type-note)" />
                <Tooltip contentStyle={{ background: 'var(--panel-2)', border: '1px solid var(--border)' }} />
                <Bar dataKey="count" fill="var(--accent)" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header-row">
          <h2>Portfolio pricing table</h2>
          {pricing ? <LoadingState label="Pricing portfolio…" /> : <span className="muted small">POST /batch · mode auto · backend calculations</span>}
        </div>
        {batch && batch.rows.length > 0 ? (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>#</th><th>Bond</th><th>Type</th><th>Currency</th><th>Status</th>
                  <th className="num">Clean /100</th><th className="num">Dirty /100</th><th className="num">Accrued /100</th>
                  <th className="num">Clean monetary</th><th className="num">Eligible CF</th><th>Path</th>
                </tr>
              </thead>
              <tbody>
                {batch.rows.map((r) => (
                  <tr key={r.index}>
                    <td className="num">{r.index}</td>
                    <td className="mono">{r.bond_id ?? '—'}</td>
                    <td>{bonds.find((b) => b.bond_id === r.bond_id)?.bond_type ?? '—'}</td>
                    <td>{r.price?.currency ?? '—'}</td>
                    <td>{r.price ? <StatusBadge status={r.price.status} /> : <StatusBadge status="ERROR" />}</td>
                    <td className="num raw" title={r.price?.clean_per_100}>{r.price ? formatMoney(r.price.clean_per_100) : '—'}</td>
                    <td className="num raw" title={r.price?.dirty_per_100}>{r.price ? formatMoney(r.price.dirty_per_100) : '—'}</td>
                    <td className="num raw" title={r.price?.accrued_per_100}>{r.price ? formatMoney(r.price.accrued_per_100) : '—'}</td>
                    <td className="num raw" title={r.price?.clean_monetary_price}>{r.price ? `${formatMoney(r.price.clean_monetary_price, 2)} ${r.price.currency}` : '—'}</td>
                    <td className="num">{r.price?.eligible_cash_flow_count ?? '—'}</td>
                    <td><StatusBadge status={r.path} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : !pricing ? <EmptyState title="No pricing rows" /> : null}
        <p className="muted small">Monetary amounts remain in each instrument's own currency. No FX conversion is applied; currencies are never summed.</p>
        <div className="badge-row"><Link className="btn btn--small" to="/pricing">Open Bond Pricing <ArrowRight size={14} /></Link></div>
      </div>
    </div>
  );
}

function countBy(values: string[]): Array<{ key: string; count: number }> {
  const counts = new Map<string, number>();
  for (const v of values) counts.set(v, (counts.get(v) ?? 0) + 1);
  return Array.from(counts.entries()).map(([key, count]) => ({ key, count })).sort((a, b) => a.key.localeCompare(b.key));
}
