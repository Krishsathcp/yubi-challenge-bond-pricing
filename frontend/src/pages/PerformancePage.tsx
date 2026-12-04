import { useState } from 'react';
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Download, Info } from 'lucide-react';
import { getBenchmarks } from '../api/client';
import type { BenchmarkWorkload } from '../api/types';
import { useAsync } from '../hooks/useAsync';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { LoadingState } from '../components/LoadingState';
import { PageHeader } from '../components/PageHeader';
import { StatCard } from '../components/StatCard';
import { downloadJson } from '../utils/download';

const FAMILIES = ['Repeated', 'Heterogeneous'];

export function PerformancePage() {
  const [family, setFamily] = useState<string>('Repeated');
  const { data, error, loading, reload } = useAsync((signal) => getBenchmarks({ signal }), []);

  const workloads = data?.workloads ?? [];
  const repeated100k = workloads.find((w) => w.family === 'Repeated' && w.bonds === 100000);
  const hetero100k = workloads.find((w) => w.family === 'Heterogeneous' && w.bonds === 100000);

  const famWorkloads = workloads.filter((w) => w.family === family).sort((a, b) => a.bonds - b.bonds);

  return (
    <div className="page">
      <PageHeader
        title="Performance Benchmarks"
        subtitle="Historical recorded Phase 9 evidence from GET /benchmarks. No live benchmark is run; nothing executes when this page opens."
        badge={<span className="badge badge--warn">historical recorded results · not live API performance</span>}
        actions={data ? <button className="btn btn--small" type="button" onClick={() => downloadJson('benchmarks.json', data)}><Download size={14} /> JSON</button> : undefined}
      />

      {loading ? <LoadingState label="Loading recorded evidence…" /> : null}
      {error ? <ErrorState error={error} title="Could not load benchmarks" onRetry={reload} /> : null}

      {data ? (
        <>
          <div className="panel">
            <div className="note-row"><Info size={14} aria-hidden="true" /><span>{data.methodology}</span></div>
            <div className="muted small">Source {data.source_document} · provenance {data.provenance} · market data {data.market_data}</div>
          </div>

          <div className="stat-grid">
            <StatCard label="Repeated 100k hybrid" value={repeated100k ? `${repeated100k.hybrid_median_s.toFixed(3)} s` : '—'} hint={repeated100k ? `Decimal ${repeated100k.decimal_median_s.toFixed(3)} s · ${repeated100k.speedup.toFixed(2)}x` : ''} />
            <StatCard label="Repeated 100k speedup" value={repeated100k ? `${repeated100k.speedup.toFixed(2)}x` : '—'} hint="end-to-end, not kernel-only" />
            <StatCard label="Heterogeneous 100k hybrid" value={hetero100k ? `${hetero100k.hybrid_median_s.toFixed(3)} s` : '—'} hint={hetero100k ? `Decimal ${hetero100k.decimal_median_s.toFixed(3)} s · ${hetero100k.speedup.toFixed(2)}x` : ''} />
            <StatCard label="Heterogeneous 100k speedup" value={hetero100k ? `${hetero100k.speedup.toFixed(2)}x` : '—'} hint="end-to-end" />
            <StatCard label="Total compared positions" value={data.numerical_verification.total_compared_positions ?? '—'} />
            <StatCard label="Tolerance violations" value={data.numerical_verification.tolerance_violations ?? '—'} tone={(data.numerical_verification.tolerance_violations ?? 0) === 0 ? 'ok' : 'error'} />
            <StatCard label="Fallback count" value={data.numerical_verification.fallback_count ?? '—'} />
            <StatCard label="Pricing errors" value={data.numerical_verification.pricing_errors ?? '—'} />
          </div>

          <div className="panel">
            <h2>Environment</h2>
            <div className="kv-grid">
              {Object.entries(data.environment).map(([k, v]) => <div key={k}><span className="muted">{k}</span><strong>{String(v)}</strong></div>)}
            </div>
          </div>

          <div className="panel">
            <div className="panel-header-row">
              <h2>Workloads</h2>
              <div className="segmented">{FAMILIES.map((f) => <button key={f} className={family === f ? 'active' : ''} type="button" onClick={() => setFamily(f)}>{f}</button>)}</div>
            </div>
            <div className="table-scroll">
              <table className="data-table">
                <thead><tr><th>Family</th><th className="num">Bonds</th><th className="num">Cash flows</th><th className="num">Unique schedules</th><th className="num">Decimal (s)</th><th className="num">Hybrid (s)</th><th className="num">Speedup</th><th className="num">Bonds/s</th><th className="num">Flows/s</th></tr></thead>
                <tbody>{workloads.map((w, i) => (
                  <tr key={i}><td>{w.family}</td><td className="num">{w.bonds}</td><td className="num">{w.cash_flows}</td><td className="num">{w.unique_schedule_signatures}</td><td className="num">{w.decimal_median_s}</td><td className="num">{w.hybrid_median_s}</td><td className="num">{w.speedup.toFixed(2)}x</td><td className="num">{w.bonds_per_sec}</td><td className="num">{w.flows_per_sec}</td></tr>
                ))}</tbody>
              </table>
            </div>
          </div>

          <div className="grid-3">
            <Chart title="Execution time vs portfolio size" data={famWorkloads} xKey="bonds" lines={[{ key: 'decimal_median_s', name: 'Decimal (s)', color: 'var(--warn)' }, { key: 'hybrid_median_s', name: 'Hybrid (s)', color: 'var(--accent)' }]} />
            <Chart title="Throughput vs portfolio size" data={famWorkloads} xKey="bonds" lines={[{ key: 'bonds_per_sec', name: 'Bonds/s', color: 'var(--teal)' }]} />
            <Chart title="Speedup vs portfolio size" data={famWorkloads} xKey="bonds" lines={[{ key: 'speedup', name: 'Speedup ×', color: 'var(--accent)' }]} />
          </div>

          <div className="grid-2">
            <div className="panel">
              <h2>Kernel timing @100k (ms, median)</h2>
              <BarChartView data={Object.entries(data.kernel_median_ms_at_100k).map(([k, v]) => ({ name: k, ms: v }))} />
              <p className="muted small">NumPy-kernel timings in milliseconds; NOT end-to-end speedup. No measured kernel-only speedup is claimed.</p>
            </div>
            <div className="panel">
              <h2>Memory @100k (MiB)</h2>
              <table className="data-table compact"><tbody>{Object.entries(data.memory_at_100k_mib).map(([k, v]) => <tr key={k}><td>{k}</td><td className="num">{v}</td></tr>)}</tbody></table>
            </div>
          </div>

          <div className="panel">
            <h2>Numerical verification</h2>
            <table className="data-table compact"><tbody>{Object.entries(data.numerical_verification).map(([k, v]) => <tr key={k}><td>{k}</td><td className="num">{v}</td></tr>)}</tbody></table>
            <p className="muted small">Per-100 & monetary bound 1e-9 + 1e-12·|ref|; structural zeros exact. See Validation & Methodology.</p>
          </div>
        </>
      ) : null}

      {!loading && !error && workloads.length === 0 ? <EmptyState title="No benchmark workloads" /> : null}
    </div>
  );
}

function Chart({ title, data, xKey, lines }: { title: string; data: Array<Record<string, unknown> | BenchmarkWorkload>; xKey: string; lines: Array<{ key: string; name: string; color: string }> }) {
  return (
    <div className="panel">
      <h3 className="subsection">{title}</h3>
      <div className="chart-box chart-box--small">
        <ResponsiveContainer width="100%" height={220}>
          <LineChart data={data}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
            <XAxis dataKey={xKey} stroke="var(--text-dim)" fontSize="var(--type-note)" />
            <YAxis stroke="var(--text-dim)" fontSize="var(--type-note)" />
            <Tooltip contentStyle={{ background: 'var(--panel-2)', border: '1px solid var(--border)' }} />
            <Legend />
            {lines.map((l) => <Line key={l.key} type="monotone" dataKey={l.key} name={l.name} stroke={l.color} dot={{ r: 2 }} />)}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function BarChartView({ data }: { data: Array<{ name: string; ms: number }> }) {
  return (
    <div className="chart-box chart-box--small">
      <ResponsiveContainer width="100%" height={200}>
        <BarChart data={data}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
          <XAxis dataKey="name" stroke="var(--text-dim)" fontSize="var(--type-note)" />
          <YAxis stroke="var(--text-dim)" fontSize="var(--type-note)" />
          <Tooltip contentStyle={{ background: 'var(--panel-2)', border: '1px solid var(--border)' }} />
          <Bar dataKey="ms" name="ms" fill="var(--accent)" />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
