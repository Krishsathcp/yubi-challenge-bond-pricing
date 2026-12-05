import { useMemo, useState } from 'react';
import { Download, FileJson, FileSpreadsheet, Play, RotateCcw, Search, Upload } from 'lucide-react';
import { estimateBodyBytes, MAX_PORTFOLIO_BONDS, MAX_REQUEST_BODY_BYTES, postBatch, validateInputs } from '../api/client';
import type { BatchMode, BatchRequestPayload, BatchResponse, Bond, ErrorPolicy } from '../api/types';
import { ContextEditor } from '../components/ContextEditor';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { PortfolioFormat } from '../components/PortfolioFormat';
import { portfolioTemplates } from '../utils/portfolioTemplates';
import { Field } from '../components/Field';
import { LoadingState } from '../components/LoadingState';
import { PageHeader } from '../components/PageHeader';
import { StatCard } from '../components/StatCard';
import { StatusBadge } from '../components/StatusBadge';
import { SyntheticBanner } from '../components/SyntheticBanner';
import { useCalculation } from '../hooks/useCalculation';
import { useWorkspace } from '../hooks/WorkspaceContext';
import { marketIssue, yieldIssue } from '../utils/compatibility';
import { parseFinancialJson } from '../utils/decimal';
import { downloadCsv, downloadJson } from '../utils/download';
import { batchRowsToCsv } from '../utils/exportData';

type SortKey = 'index' | 'bond_id' | 'clean_per_100' | 'clean_monetary_price' | 'accrued_interest' | 'eligible_cash_flow_count' | 'path';
type SortDir = 'asc' | 'desc';

const PAGE_SIZES = [25, 50, 100];

export function BatchPricingPage() {
  const ws = useWorkspace();
  const [mode, setMode] = useState<BatchMode>('auto');
  const [chunkSize, setChunkSize] = useState('1000');
  const [includeDetails, setIncludeDetails] = useState(false);
  const [errorPolicy, setErrorPolicy] = useState<ErrorPolicy>('collect-errors');
  const [annualYield, setAnnualYield] = useState('');
  const [compoundingFrequency, setCompoundingFrequency] = useState('');
  const [source, setSource] = useState<'sample' | 'json' | 'csv'>('sample');
  const [uploadedBonds, setUploadedBonds] = useState<Bond[] | null>(null);
  const [uploadedCsv, setUploadedCsv] = useState<string | null>(null);
  const [uploadName, setUploadName] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<unknown>(null);
  const [clientError, setClientError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [sortKey, setSortKey] = useState<SortKey>('index');
  const [sortDir, setSortDir] = useState<SortDir>('asc');
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(50);
  const [showContext, setShowContext] = useState(false);

  const context = ws.context;

  const [uploadedCount, setUploadedCount] = useState<number | null>(null);
  const [validating, setValidating] = useState(false);
  const templates = useMemo(() => portfolioTemplates(ws.bonds), [ws.bonds]);

  const [resetNonce, setResetNonce] = useState(0);
  const inputs = useMemo(() => ({ source, uploadedBonds, uploadedCsv, bonds: ws.bonds, market: ws.market, context, mode, chunkSize, includeDetails, errorPolicy, annualYield, compoundingFrequency, resetNonce }),
    [source, uploadedBonds, uploadedCsv, ws.bonds, ws.market, context, mode, chunkSize, includeDetails, errorPolicy, annualYield, compoundingFrequency, resetNonce]);
  const { result, error: pricingError, loading: submitting, calculate } = useCalculation<{ response: BatchResponse; elapsed: number }>(inputs);
  const response = result?.response ?? null;
  const clientElapsedMs = result?.elapsed ?? null;
  const error = uploadError ?? pricingError;

  async function upload(file: File, format: 'json' | 'csv') {
    setClientError(null);
    setUploadError(null);
    setUploadName(null);
    setUploadedCount(null);
    setUploadedBonds(null);
    setUploadedCsv(null);
    setValidating(true);
    try {
      if (file.size > MAX_REQUEST_BODY_BYTES) throw new Error('File exceeds 10 MiB. Split the portfolio.');
      const text = await file.text();
      let bonds: Bond[] | undefined;
      if (format === 'json') {
        const parsed = parseFinancialJson(text, [
          'face_value', 'coupon_rate', 'redemption_factor', 'spread', 'floor_rate', 'cap_rate',
        ]) as { bonds?: unknown } | unknown[] | null;
        const list = Array.isArray(parsed) ? parsed : parsed?.bonds;
        if (!Array.isArray(list)) throw new Error('Use a JSON array or an object with a bonds array.');
        if (!list.length || list.length > MAX_PORTFOLIO_BONDS) {
          throw new Error(`Provide 1–${MAX_PORTFOLIO_BONDS} bond positions.`);
        }
        bonds = list as Bond[];
      } else if (!text.trim()) {
        throw new Error('CSV is empty. Include a header and at least one bond.');
      }
      const payload = bonds ? { bonds } : { bonds_csv: text };
      if (estimateBodyBytes(payload) > MAX_REQUEST_BODY_BYTES) {
        throw new Error('Encoded upload exceeds 10 MiB. Split the portfolio.');
      }
      const validation = await validateInputs(payload);
      if (!validation.bonds_count) throw new Error('The file contains no valid bond positions.');
      setUploadedCount(validation.bonds_count);
      setUploadName(file.name);
      if (bonds) setUploadedBonds(bonds);
      else setUploadedCsv(text);
    } catch (err) {
      setUploadError(err);
      setClientError(`Could not load ${format.toUpperCase()}. Check the indicated field or row against View file format.`);
    } finally {
      setValidating(false);
    }
  }

  const explicitYield = !!annualYield.trim();
  const periodicYield = explicitYield && (context?.yield_compounding ?? 'PERIODIC') === 'PERIODIC';
  const modeIssue = marketIssue(ws.market, context) ?? (explicitYield
    ? yieldIssue(context?.yield_day_count, context?.yield_compounding ?? 'PERIODIC', compoundingFrequency, annualYield)
    : null);
  const chunk = Number(chunkSize);
  const chunkIssue = !Number.isInteger(chunk) || chunk < 1 || chunk > MAX_PORTFOLIO_BONDS
    ? `Chunk size must be an integer from 1 to ${MAX_PORTFOLIO_BONDS}.`
    : null;
  const hasPortfolio = source === 'sample' ? ws.bonds.length > 0 : source === 'json' ? !!uploadedBonds : !!uploadedCsv;

  async function run() {
    if (!context || validating || submitting || modeIssue || chunkIssue || !hasPortfolio) return;
    setClientError(null);
    setUploadError(null);
    const payload: BatchRequestPayload = {
      market: ws.market,
      context,
      mode,
      chunk_size: chunk,
      include_details: includeDetails,
      error_policy: errorPolicy,
    };
    if (annualYield.trim() !== '') payload.annual_yield = annualYield.trim();
    if (periodicYield) payload.compounding_frequency = Number(compoundingFrequency);

    if (source === 'csv' && uploadedCsv) {
      payload.bonds_csv = uploadedCsv;
    } else if (source === 'json' && uploadedBonds) {
      if (uploadedBonds.length > MAX_PORTFOLIO_BONDS) { setClientError(`Portfolio exceeds ${MAX_PORTFOLIO_BONDS} positions.`); return; }
      payload.bonds = uploadedBonds;
    } else if (source === 'sample') {
      if (ws.bonds.length === 0) { setClientError('No sample portfolio available.'); return; }
      payload.bonds = ws.bonds;
    } else {
      setClientError('Choose and validate a portfolio file before pricing.');
      return;
    }

    const bytes = estimateBodyBytes(payload);
    if (bytes > MAX_REQUEST_BODY_BYTES) {
      setClientError(`Request body ≈ ${(bytes / (1024 * 1024)).toFixed(2)} MiB exceeds the 10 MiB limit. Reduce the portfolio.`);
      return;
    }

    setPage(0);
    await calculate(async (signal) => {
      const started = performance.now();
      const response = await postBatch(payload, { signal });
      return { response, elapsed: performance.now() - started };
    });
  }

  const filteredSorted = useMemo(() => {
    const rows = response?.rows ?? [];
    const q = query.trim().toLowerCase();
    const filtered = q === '' ? rows : rows.filter((r) =>
      (r.bond_id ?? '').toLowerCase().includes(q) ||
      r.path.toLowerCase().includes(q) ||
      (r.error_type ?? '').toLowerCase().includes(q) ||
      (r.error ?? '').toLowerCase().includes(q) ||
      (r.fallback_reason ?? '').toLowerCase().includes(q) ||
      String(r.index).includes(q));
    const value = (key: SortKey, row: (typeof rows)[number]): string | number => {
      switch (key) {
        case 'index': return row.index;
        case 'bond_id': return row.bond_id ?? '';
        case 'path': return row.path;
        case 'clean_per_100': return numOrNaN(row.price?.clean_per_100);
        case 'clean_monetary_price': return numOrNaN(row.price?.clean_monetary_price);
        case 'accrued_interest': return numOrNaN(row.price?.accrued_interest);
        case 'eligible_cash_flow_count': return row.price?.eligible_cash_flow_count ?? -1;
        default: return 0;
      }
    };
    const sorted = [...filtered].sort((a, b) => {
      const va = value(sortKey, a); const vb = value(sortKey, b);
      if (typeof va === 'number' && typeof vb === 'number') {
        const na = Number.isNaN(va) ? Number.NEGATIVE_INFINITY : va;
        const nb = Number.isNaN(vb) ? Number.NEGATIVE_INFINITY : vb;
        return sortDir === 'asc' ? na - nb : nb - na;
      }
      const sa = String(va); const sb = String(vb);
      return sortDir === 'asc' ? sa.localeCompare(sb) : sb.localeCompare(sa);
    });
    return sorted;
  }, [response, query, sortKey, sortDir]);

  const pageCount = Math.max(1, Math.ceil(filteredSorted.length / pageSize));
  const pageRows = filteredSorted.slice(page * pageSize, page * pageSize + pageSize);
  const eligibleTotal = (response?.rows ?? []).reduce((a, r) => a + (r.price?.eligible_cash_flow_count ?? 0), 0);
  const numpyCount = response?.path_counts.NUMPY_FLOAT64 ?? 0;
  const fallbackCount = response?.path_counts.DECIMAL_FALLBACK ?? 0;

  function toggleSort(key: SortKey) {
    if (sortKey === key) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    else { setSortKey(key); setSortDir('asc'); }
  }

  return (
    <div className="page">
      <PageHeader
        title="Portfolio Batch Pricing"
        subtitle="POST /batch against the verified engine. Reference, optimized and auto modes; compact or detailed output; ordered rows; typed per-position errors."
        badge={<span className="badge badge--neutral">max {MAX_PORTFOLIO_BONDS} positions · 10 MiB · 4 slots</span>}
      />
      <SyntheticBanner provenance={ws.provenance} />

      <div className="two-col">
        <section className="panel">
          <h2>Portfolio source</h2>
          <PortfolioFormat templates={templates} />
          <div className="segmented" role="group" aria-label="Portfolio source">
            <button className={source === 'sample' ? 'active' : ''} disabled={validating} onClick={() => { setUploadError(null); setClientError(null); setSource('sample'); setUploadName(null); setUploadedCount(null); setUploadedBonds(null); setUploadedCsv(null); }} type="button">Sample portfolio</button>
            <button className={source === 'json' ? 'active' : ''} disabled={validating} onClick={() => { setUploadError(null); setClientError(null); setSource('json'); }} type="button"><FileJson size={13} /> Upload JSON</button>
            <button className={source === 'csv' ? 'active' : ''} disabled={validating} onClick={() => { setUploadError(null); setClientError(null); setSource('csv'); }} type="button"><FileSpreadsheet size={13} /> Upload CSV</button>
          </div>
          {source === 'sample' ? <p className="muted small">{ws.bonds.length} synthetic bonds from GET /samples.</p> : null}
          {source === 'json' ? (
            <label className="upload-zone">
              <Upload size={16} /> <span>Choose JSON file (array or {'{bonds: [...]}'})</span>
              <input type="file" disabled={validating} accept=".json,application/json" onChange={(e) => { const f = e.target.files?.[0]; if (f) void upload(f, "json"); e.currentTarget.value = ""; }} />
            </label>
          ) : null}
          {source === 'csv' ? (
            <label className="upload-zone">
              <Upload size={16} /> <span>Choose CSV (backend strict ingestion)</span>
              <input type="file" disabled={validating} accept=".csv,text/csv" onChange={(e) => { const f = e.target.files?.[0]; if (f) void upload(f, "csv"); e.currentTarget.value = ""; }} />
            </label>
          ) : null}
          {validating ? <LoadingState label="Validating portfolio file…" /> : null}
          {uploadName && ((source === 'json' && uploadedBonds) || (source === 'csv' && uploadedCsv)) ?
            <p className="muted small" role="status">Loaded <strong>{uploadName}</strong> · {uploadedCount} bonds</p> : null}

          <h3 className="subsection">Execution</h3>
          <div className="form-grid">
            <Field label="Mode" help="reference = all Decimal; optimized = hybrid NumPy; auto = qualified hybrid with Decimal fallback.">
              <select value={mode} onChange={(e) => setMode(e.target.value as BatchMode)}>
                <option value="auto">auto</option>
                <option value="reference">reference</option>
                <option value="optimized">optimized</option>
              </select>
            </Field>
            <Field error={chunkIssue} label="Chunk size" help={`1–${MAX_PORTFOLIO_BONDS}.`}>
              <input type="number" min={1} max={MAX_PORTFOLIO_BONDS} value={chunkSize} onChange={(e) => setChunkSize(e.target.value)} />
            </Field>
            <Field label="Detail" help="include_details adds per-flow PV + accruals per row.">
              <select value={includeDetails ? 'true' : 'false'} onChange={(e) => setIncludeDetails(e.target.value === 'true')}>
                <option value="false">compact</option>
                <option value="true">detailed</option>
              </select>
            </Field>
            <Field label="Error policy" help="fail-fast stops at first invalid position; collect-errors returns typed rows.">
              <select value={errorPolicy} onChange={(e) => setErrorPolicy(e.target.value as ErrorPolicy)}>
                <option value="collect-errors">collect-errors</option>
                <option value="fail-fast">fail-fast</option>
              </select>
            </Field>
            <Field label="Annual yield (optional)" unit="annual decimal" help="Explicit-yield batch; uses Decimal fallback; mutually exclusive with market discounting in practice.">
              <input inputMode="decimal" value={annualYield} onChange={(e) => setAnnualYield(e.target.value)} placeholder="market curve" />
            </Field>
            <Field label="Compounding frequency" unit="per year" help="Required only for periodic explicit yield.">
              <input type="number" min={1} max={12} disabled={!periodicYield} value={compoundingFrequency} onChange={(e) => setCompoundingFrequency(e.target.value)} placeholder="1–12" />
            </Field>
          </div>
        </section>

        <section className="panel">
          <div className="panel-header-row">
            <h2>Valuation context</h2>
            <button className="btn btn--small btn--ghost" type="button" onClick={() => setShowContext((s) => !s)}>{showContext ? 'Hide' : 'Edit'}</button>
          </div>
          {showContext && context ? <ContextEditor context={context} onChange={ws.setContext} showYieldConventions={explicitYield} disabled={submitting} /> : null}
          <p className="muted small">Snapshot {ws.market?.snapshot_id ?? '—'} · context {context?.snapshot_id ?? '—'}</p>
          <button className="btn btn--small btn--ghost" type="button" disabled={validating || submitting} onClick={() => { setResetNonce((n) => n + 1); setUploadError(null); setClientError(null); setSource('sample'); setUploadName(null); setUploadedCount(null); setUploadedBonds(null); setUploadedCsv(null); }}><RotateCcw size={13} /> Reset</button>
        </section>
      </div>

      {clientError ? <div className="state-block state-block--error" role="alert">{clientError}</div> : null}

      {modeIssue ? <p className="field-error" role="alert">{modeIssue} {explicitYield && !showContext ? <button type="button" className="btn btn--small" onClick={() => setShowContext(true)}>Edit valuation context</button> : null}</p> : null}
      <div className="form-actions">
        <button className="btn btn--primary" type="button" onClick={run} disabled={submitting || validating || !context || !hasPortfolio || !!modeIssue || !!chunkIssue}>
          <Play size={15} /> {submitting ? 'Pricing portfolio…' : 'Run batch pricing'}
        </button>
      </div>

      {submitting ? <LoadingState label="Submitting portfolio to backend…" /> : null}
      {error ? <ErrorState error={error} title="Batch request failed" onRetry={run} /> : null}

      {response ? (
        <>
          <div className="stat-grid">
            <StatCard label="Total positions" value={response.total_positions} />
            <StatCard label="Successful" value={response.succeeded_positions} tone="ok" />
            <StatCard label="Failed" value={response.failed_positions} tone={response.failed_positions > 0 ? 'error' : 'neutral'} />
            <StatCard label="NumPy optimized" value={numpyCount} hint="path NUMPY_FLOAT64" />
            <StatCard label="Decimal fallback" value={fallbackCount} hint="path DECIMAL_FALLBACK" />
            <StatCard label="Decimal reference" value={response.path_counts.DECIMAL_REFERENCE ?? 0} />
            <StatCard label="Backend elapsed" value={`${response.elapsed_ms.toFixed(3)} ms`} hint="actual engine time" />
            <StatCard label="Throughput" value={`${response.throughput_bonds_per_sec.toFixed(2)}/s`} hint="successful bonds/sec, backend" />
            <StatCard label="Client request elapsed" value={clientElapsedMs !== null ? `${clientElapsedMs.toFixed(1)} ms` : '—'} hint="wall time incl. network" />
            <StatCard label="Eligible cash flows" value={eligibleTotal} hint="sum over successful rows" />
            <StatCard label="Mode" value={response.requested_mode} hint={response.method} />
            <StatCard label="Chunk size" value={response.chunk_size} />
          </div>

          {Object.keys(response.fallback_reasons).length > 0 ? (
            <div className="panel">
              <h3 className="subsection">Fallback reasons</h3>
              <ul className="kv-list">
                {Object.entries(response.fallback_reasons).map(([reason, count]) => <li key={reason}><span className="mono">{reason}</span> <strong>{count}</strong></li>)}
              </ul>
            </div>
          ) : null}

          {response.failed_positions > 0 ? (
            <div className="panel">
              <h3 className="subsection">Failed positions</h3>
              <ul className="kv-list">
                {response.rows.filter((r) => r.path === 'ERROR').map((r) => (
                  <li key={r.index}><span className="mono">#{r.index} {r.bond_id ?? ''}</span> <span className="badge badge--error">{r.error_type ?? 'ERROR'}</span> {r.error ?? ''}</li>
                ))}
              </ul>
            </div>
          ) : null}

          <div className="panel">
            <div className="panel-header-row">
              <h2>Results</h2>
              <div className="badge-row">
                <button className="btn btn--small" type="button" onClick={() => downloadCsv('batch-pricing.csv', batchRowsToCsv(response.rows))}><Download size={14} /> CSV</button>
                <button className="btn btn--small" type="button" onClick={() => downloadJson('batch-pricing.json', response)}><Download size={14} /> JSON</button>
              </div>
            </div>

            <div className="toolbar">
              <div className="search">
                <Search size={14} aria-hidden="true" />
                <input placeholder="Filter by bond, path, error…" value={query} onChange={(e) => { setQuery(e.target.value); setPage(0); }} aria-label="Filter results" />
              </div>
              <span className="muted small">{filteredSorted.length} of {response.rows.length} rows</span>
              <label className="muted small">Page size{' '}
                <select value={pageSize} onChange={(e) => { setPageSize(Number(e.target.value)); setPage(0); }}>{PAGE_SIZES.map((n) => <option key={n} value={n}>{n}</option>)}</select>
              </label>
            </div>

            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <SortTh k="index" label="#" sortKey={sortKey} sortDir={sortDir} onSort={toggleSort} />
                    <SortTh k="bond_id" label="Bond" sortKey={sortKey} sortDir={sortDir} onSort={toggleSort} />
                    <th>Path</th>
                    <th>Currency</th><th>Status</th>
                    <SortTh k="clean_per_100" label="Clean /100" sortKey={sortKey} sortDir={sortDir} onSort={toggleSort} num />
                    <SortTh k="clean_monetary_price" label="Clean monetary" sortKey={sortKey} sortDir={sortDir} onSort={toggleSort} num />
                    <SortTh k="accrued_interest" label="Accrued" sortKey={sortKey} sortDir={sortDir} onSort={toggleSort} num />
                    <SortTh k="eligible_cash_flow_count" label="CF" sortKey={sortKey} sortDir={sortDir} onSort={toggleSort} num />
                    <th>Fallback</th><th>Error</th>
                  </tr>
                </thead>
                <tbody>
                  {pageRows.map((r) => (
                    <tr key={r.index}>
                      <td className="num">{r.index}</td>
                      <td className="mono">{r.bond_id ?? '—'}</td>
                      <td><StatusBadge status={r.path} /></td>
                      <td>{r.price?.currency ?? '—'}</td>
                      <td>{r.price ? <StatusBadge status={r.price.status} /> : '—'}</td>
                      <td className="num raw" title={r.price?.clean_per_100}>{r.price?.clean_per_100 ?? '—'}</td>
                      <td className="num raw" title={r.price?.clean_monetary_price}>{r.price ? `${r.price.clean_monetary_price}` : '—'}</td>
                      <td className="num raw" title={r.price?.accrued_interest}>{r.price?.accrued_interest ?? '—'}</td>
                      <td className="num">{r.price?.eligible_cash_flow_count ?? '—'}</td>
                      <td className="muted small">{r.fallback_reason ?? ''}</td>
                      <td className="error-cell small">{r.error ? `${r.error_type ?? ''} ${r.error}`.trim() : ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="pagination">
              <button className="btn btn--small" disabled={page <= 0} onClick={() => setPage((p) => p - 1)} type="button">Prev</button>
              <span className="muted small">Page {page + 1} / {pageCount}</span>
              <button className="btn btn--small" disabled={page >= pageCount - 1} onClick={() => setPage((p) => p + 1)} type="button">Next</button>
            </div>
          </div>

          <div className="panel">
            <h3 className="subsection">Request-scoped caches</h3>
            <table className="data-table">
              <thead><tr><th>Cache</th><th className="num">Hits</th><th className="num">Misses</th><th className="num">Entries</th><th className="num">Capacity</th></tr></thead>
              <tbody>
                {([['schedule', response.schedule_cache], ['discount', response.discount_cache], ['fixing/projection', response.fixing_projection_cache]] as const).map(([name, c]) => (
                  <tr key={name}><td>{name}</td><td className="num">{c.hits}</td><td className="num">{c.misses}</td><td className="num">{c.entries}</td><td className="num">{c.capacity}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}

      {!response && !submitting && !error ? <EmptyState title="No batch run yet" detail="Choose a source, set execution options, and run batch pricing." /> : null}
    </div>
  );
}

function numOrNaN(s: string | null | undefined): number {
  if (s === null || s === undefined) return Number.NaN;
  const n = Number(s);
  return Number.isFinite(n) ? n : Number.NaN;
}

function SortTh({ k, label, sortKey, sortDir, onSort, num }: { k: SortKey; label: string; sortKey: SortKey; sortDir: SortDir; onSort: (k: SortKey) => void; num?: boolean }) {
  const active = sortKey === k;
  return (
    <th className={num ? 'num' : ''}>
      <button type="button" className="sort-btn" onClick={() => onSort(k)}>
        {label} {active ? (sortDir === 'asc' ? '▲' : '▼') : ''}
      </button>
    </th>
  );
}
