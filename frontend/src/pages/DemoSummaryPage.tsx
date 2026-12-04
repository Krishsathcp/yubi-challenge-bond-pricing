import { useEffect, useRef } from 'react';
import { ArrowRight, ChartNoAxesCombined, CheckCircle2, CircleAlert, Download, ExternalLink, LayoutDashboard, X } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { getBenchmarks, getExecutionReport, getValidation } from '../api/client';
import { isApiError } from '../api/errors';
import { EXECUTION_PATH, QUOTES, executionBudget, executionCsv } from '../api/execution';
import type { ExecutionReport, ExecutionResult } from '../api/execution';
import { ErrorState } from '../components/ErrorState';
import { LoadingState } from '../components/LoadingState';
import { useAsync } from '../hooks/useAsync';
import { formatDecimalDisplay } from '../utils/decimal';
import { downloadCsv, downloadJson } from '../utils/download';
import '../styles/demo-summary.css';

const launcher = 'uv run --no-project --python 3.12.16 python scripts/run_evaluator.py';
const bondTypes: Record<string, string> = {
  FIXED_RATE: 'Fixed-rate bond',
  ZERO_COUPON: 'Zero-coupon bond',
  FLOATING_RATE: 'Floating-rate bond',
};
const seconds = (n?: number | null) => n == null ? 'Unavailable' : `${n.toFixed(3)} s`;

function DashboardLink() {
  return <div className="demo-entry">
    <Link className="btn btn--primary demo-dashboard" to="/" replace>
      <LayoutDashboard size={25} aria-hidden="true" /> Enter Dashboard <ArrowRight size={23} aria-hidden="true" />
    </Link>
    <p>Explore all nine financial analytics modules.</p>
  </div>;
}

function FinancialResult({ result }: { result: ExecutionResult }) {
  return (
    <article className="demo-result">
      <div className="demo-row"><h3>{bondTypes[result.bond_type] ?? result.bond_type}</h3>
        <span className={result.validation === 'passed' ? 'demo-ok' : 'demo-warn'}>{result.validation === 'passed' ? 'Passed' : 'Failed'}</span>
      </div>
      <p className="demo-bond mono">{result.bond_id}</p>
      <div className="demo-quote">
        <span>Clean per 100 · {result.actual.currency}</span>
        <strong>{formatDecimalDisplay(result.actual.clean_per_100)}</strong>
        <span>Expected {formatDecimalDisplay(result.expected.clean_per_100)} {result.expected.currency}</span>
      </div>
      <p className="demo-muted">Comparison: {result.comparison === 'exact' ? 'Exact Decimal match' : result.comparison}</p>
      <details className="demo-details">
        <summary>Full-precision values</summary>
        <dl>
          {(Object.keys(QUOTES) as (keyof typeof QUOTES)[]).map((key) => (
            <div key={key}>
              <dt>{QUOTES[key]}</dt>
              <dd>Actual <code>{result.actual[key]}</code> {result.actual.currency}</dd>
              <dd>Expected <code>{result.expected[key]}</code> {result.expected.currency}</dd>
            </div>
          ))}
        </dl>
      </details>
    </article>
  );
}

function LiveExecution({ report }: { report: ExecutionReport }) {
  const times = report.timings_seconds;
  const budget = executionBudget(report);
  const passed = report.status === 'passed';
  const withinBudget = report.time_limit.status === 'within_limit' && times.total <= report.time_limit.seconds;
  const validations = report.results.filter((result) => result.validation === 'passed').length;
  const metrics = [
    ['Docker build', seconds(times.docker_build)],
    ['Application readiness', seconds(times.application_readiness)],
    ['Sample evaluation', seconds(times.sample_evaluation)],
    ['Financial validations', `${validations} / ${report.results.length}`],
  ];

  return (
    <>
      <section className="demo-execution" aria-label="Current execution">
        <div className="demo-execution-main">
          <div className={`demo-status ${passed ? 'demo-ok' : 'demo-warn'}`}>
            {passed ? <CheckCircle2 size={18} aria-hidden="true" /> : <CircleAlert size={18} aria-hidden="true" />}
            {passed ? 'Execution verified' : 'Execution failed'}
          </div>
          <div className="demo-time">{times.total.toFixed(3)} <span>s</span></div>
          <div className="demo-muted">Total measured execution</div>
          <div className="demo-budget-label"><span>{withinBudget ? 'Within time budget' : 'Time budget exceeded'}</span><span>{budget.percent.toFixed(1)}% consumed</span></div>
          <progress className={withinBudget ? '' : 'demo-over-budget'} aria-label="Execution time budget consumed" max={report.time_limit.seconds} value={Math.min(times.total, report.time_limit.seconds)} />
          <div className="demo-budget-label"><span>{report.time_limit.seconds} s budget</span><span>{seconds(budget.remaining)} remaining</span></div>
        </div>
        <div className="demo-execution-side">
          <dl className="demo-metrics">
            {metrics.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
          </dl>
          <dl className="demo-meta">
            <div><dt>Execution ID</dt><dd className="mono">{report.execution_id}</dd></div>
            <div><dt>Started (UTC)</dt><dd><time dateTime={report.started_at_utc}>{new Date(report.started_at_utc).toISOString()}</time></dd></div>
          </dl>
        </div>
      </section>
      <p className="demo-boundary">Measured from the launcher’s Docker check to immediately before report publication. Browser launch and report readback occur afterward.</p>
      <section className="demo-section" aria-labelledby="demo-live-heading">
        <div className="demo-section-heading"><h2 id="demo-live-heading">Live financial verification</h2><span>Synthetic sample portfolio</span></div>
        {report.results.length > 0 ? <div className="demo-results">{report.results.map((result, index) => <FinancialResult key={`${result.bond_id}-${index}`} result={result} />)}</div> : <p>No financial results were recorded.</p>}
      </section>
      <div className="demo-actions" aria-label="Execution report downloads">
        <a className="btn" href={EXECUTION_PATH} target="_blank" rel="noreferrer">View raw JSON <ExternalLink size={14} aria-hidden="true" /></a>
        <button className="btn" type="button" onClick={() => downloadJson('execution-report.json', report)}><Download size={15} aria-hidden="true" /> Download report JSON</button>
        <button className="btn" type="button" onClick={() => downloadCsv('financial-verification.csv', executionCsv(report))}><Download size={15} aria-hidden="true" /> Download results CSV</button>
      </div>
    </>
  );
}

function HistoricalEvidence() {
  const benchmarks = useAsync((signal) => getBenchmarks({ signal }), []);
  const validation = useAsync((signal) => getValidation({ signal }), []);
  const workloads = benchmarks.data?.workloads.filter((workload) => workload.bonds === 100000);
  const counts = validation.data?.historical_phase9_counts;

  return (
    <section className="demo-section" aria-labelledby="demo-evidence-heading">
      <div className="demo-section-heading"><h2 id="demo-evidence-heading">Historical evidence</h2><span>Recorded Phase 9 results</span></div>
      <div className="demo-evidence">
        <article className="demo-result">
          <h3>100,000-position benchmarks</h3>
          <p className="demo-muted">Equivalent synthetic Python-engine workloads.</p>
          {benchmarks.loading ? <LoadingState label="Loading recorded benchmarks…" /> :
            workloads?.length ? <div className="demo-table"><table><caption className="demo-sr-only">Historical batch performance</caption>
              <thead><tr><th scope="col">Workload</th><th scope="col">Decimal</th><th scope="col">Hybrid</th><th scope="col">Speedup</th></tr></thead>
              <tbody>{workloads.map((w) => <tr key={w.family}><th scope="row">{w.family}</th><td>{seconds(w.decimal_median_s)}</td><td>{seconds(w.hybrid_median_s)}</td><td>{w.speedup}×</td></tr>)}</tbody>
            </table></div> : <p>Recorded benchmarks unavailable.</p>}
        </article>
        <article className="demo-result">
          <h3>Recorded validation</h3>
          <p className="demo-muted">These checks predate this launcher run.</p>
          {validation.loading ? <LoadingState label="Loading recorded validation…" /> : counts ?
            <dl className="demo-metrics">
              <div><dt>Historical regression tests</dt><dd>{counts.total_tests_passed ?? 'Unavailable'}</dd></div>
              <div><dt>QuantLib comparisons</dt><dd>{counts.quantlib_reference_cases ?? 'Unavailable'}</dd></div>
              <div><dt>Frozen fixtures</dt><dd>{counts.frozen_reference_fixtures ?? 'Unavailable'}</dd></div>
            </dl> : <p>Recorded validation unavailable.</p>}
        </article>
      </div>
    </section>
  );
}

export function DemoSummaryPage() {
  const dialog = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const dismiss = () => navigate('/', { replace: true });
  useEffect(() => {
    const modal = dialog.current;
    if (!modal || typeof modal.showModal !== 'function') return;
    modal.showModal();
    return () => { if (modal.open) modal.close(); };
  }, []);
  const execution = useAsync((signal) => getExecutionReport({ signal }), []);
  const missing = isApiError(execution.error) && execution.error.status === 404;

  return (
    <dialog ref={dialog} className="demo-modal demo-page" aria-labelledby="demo-title"
      onCancel={(event) => { event.preventDefault(); dismiss(); }}>
      <header className="demo-header">
        <div className="demo-brand"><div className="brand-mark" aria-hidden="true"><ChartNoAxesCombined size={21} /></div>BondEngine</div>
        <div className="demo-header-actions">
          <a className="btn" href="/docs" target="_blank" rel="noreferrer">Swagger API <ExternalLink size={14} aria-hidden="true" /></a>
          <button className="btn demo-close" type="button" autoFocus aria-label="Close execution summary" onClick={dismiss}><X size={24} aria-hidden="true" /></button>
        </div>
      </header>
      <div className="demo-body">
        <div className="demo-intro">
          <div><p className="demo-challenge">Yubi Engineering Campus Challenge · Problem 01</p>
          <h1 id="demo-title">High-Precision Bond Pricing Engine</h1><p className="demo-subtitle">Execution Summary</p></div>
          <DashboardLink />
        </div>
        {execution.loading ? <LoadingState label="Loading execution report…" /> : missing ?
          <section className="demo-result" role="status">
            <h2>No execution report available</h2>
            <p>Generate one from the repository root, then open the Demo Summary URL printed by the launcher.</p>
            <pre><code>{launcher}</code></pre>
          </section> : execution.error ?
            <ErrorState error={execution.error} title="Execution report unavailable" onRetry={execution.reload} /> :
            execution.data && <LiveExecution report={execution.data} />}
        <HistoricalEvidence />
      </div>
    </dialog>
  );
}
