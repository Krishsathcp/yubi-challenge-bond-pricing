import { BookOpenCheck, ShieldCheck } from 'lucide-react';
import { getCapabilities, getValidation } from '../api/client';
import { useAsync } from '../hooks/useAsync';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { LoadingState } from '../components/LoadingState';
import { PageHeader } from '../components/PageHeader';
import { StatCard } from '../components/StatCard';

/** Verified Phase 10A total (independent run); NOT read from the API. */
const PHASE_10A_VERIFIED_TEST_COUNT = 379;

export function ValidationPage() {
  const validation = useAsync((signal) => getValidation({ signal }), []);
  const capabilities = useAsync((signal) => getCapabilities({ signal }), []);

  const v = validation.data;
  const counts = v?.historical_phase9_counts ?? {};
  const caps = capabilities.data;

  return (
    <div className="page">
      <PageHeader
        title="Validation & Methodology"
        subtitle="Recorded validation evidence from GET /validation. Historical Phase 9 results are packaged with the API; nothing is re-run on request."
        badge={<span className="badge badge--ok"><ShieldCheck size={12} /> recorded evidence</span>}
      />

      {validation.loading ? <LoadingState label="Loading validation evidence…" /> : null}
      {validation.error ? <ErrorState error={validation.error} title="Could not load validation" onRetry={validation.reload} /> : null}

      {v ? (
        <>
          <div className="panel">
            <h2>Phase 9 vs Phase 10A test counts</h2>
            <div className="stat-grid">
              <StatCard label="Historical Phase 9 tests" value={counts.total_tests_passed ?? '—'} hint={`recorded · ${v.provenance}`} />
              <StatCard label="Verified Phase 10A total" value={PHASE_10A_VERIFIED_TEST_COUNT} hint="backend suite incl. API integration (independent verification)" tone="ok" />
              <StatCard label="QuantLib comparison cases" value={counts.quantlib_reference_cases ?? '—'} />
              <StatCard label="Frozen fixtures" value={counts.frozen_reference_fixtures ?? '—'} hint={`market ${counts.frozen_market_numpy_fixtures ?? '—'} · explicit-yield ${counts.frozen_explicit_yield_decimal_fallback_fixtures ?? '—'}`} />
              <StatCard label="Compared benchmark positions" value={counts.compared_benchmark_positions ?? '—'} />
              <StatCard label="Tolerance violations" value={counts.benchmark_tolerance_violations ?? '—'} tone={(counts.benchmark_tolerance_violations ?? 0) === 0 ? 'ok' : 'error'} />
              <StatCard label="Phase 9 elapsed" value={counts.elapsed_seconds ? `${counts.elapsed_seconds} s` : '—'} />
            </div>
            <p className="muted small">The 379-test Phase 10A total includes the 367 preserved Phase 9 tests plus API integration tests; it is verified externally, not emitted by this endpoint.</p>
          </div>

          <div className="grid-2">
            <div className="panel">
              <h2>Numerical tolerance policy</h2>
              <table className="data-table data-table--wrap compact"><tbody>{Object.entries(v.tolerance_policy).map(([k, val]) => <tr key={k}><td className="mono small">{k}</td><td className="mono small">{val}</td></tr>)}</tbody></table>
            </div>
            <div className="panel">
              <h2>Determinism & precision</h2>
              <table className="data-table data-table--wrap compact"><tbody>{Object.entries(v.determinism_and_precision).map(([k, val]) => <tr key={k}><td className="mono small">{k}</td><td className="small">{val}</td></tr>)}</tbody></table>
            </div>
          </div>

          <div className="grid-2">
            <div className="panel">
              <h2>Supported financial scope</h2>
              <ul className="kv-list">{v.supported_scope.map((s, i) => <li key={i}>{s}</li>)}</ul>
            </div>
            <div className="panel">
              <h2>Known limitations</h2>
              <ul className="kv-list">{v.known_limitations.map((s, i) => <li key={i}>{s}</li>)}</ul>
            </div>
          </div>
        </>
      ) : null}

      <div className="panel">
        <h2><BookOpenCheck size={16} /> Hybrid architecture</h2>
        <p className="muted small">Concise description of the verified Phase 9/Phase 10A engine. No financial mathematics is implemented in React.</p>
        <ol className="method-list">
          <li><strong>Decimal reference engine.</strong> Authoritative pricing uses 28-digit Python <code>Decimal</code> with inexact-underflow trapped; outputs are decimal strings; deterministic replay.</li>
          <li><strong>Shared financial preparation.</strong> Schedule generation, cash-flow construction, accruals, FRN fixing/projection and settlement filtering are shared between reference and optimized paths.</li>
          <li><strong>Request-scoped caches.</strong> Per-request schedule, discount and fixing/projection caches; no cross-request state.</li>
          <li><strong>NumPy PV accumulation.</strong> Optional chunked binary64 present-value accumulation per chunk for qualified market-curve workloads.</li>
          <li><strong>Numerical safety qualification.</strong> Inputs are qualified for binary64 range and shape; candidates are verified against Decimal tolerance bounds (per-100 & monetary 1e-9 + 1e-12·|ref|; structural zeros exact).</li>
          <li><strong>Decimal fallback.</strong> Unqualified rows fall back to Decimal (<code>DECIMAL_FALLBACK</code>, e.g. EXPLICIT_YIELD_REFERENCE_ONLY, BINARY64_RANGE); explicit-yield batches are Decimal; failures are typed per position.</li>
        </ol>
      </div>

      {caps ? (
        <div className="panel">
          <h2>Capabilities</h2>
          <div className="muted small">
            phase {caps.phase} · pricing {String(caps.pricing_implemented)} · batch {String(caps.batch_implemented)} · demand {String(caps.demand_implemented)} ·
            bonds {caps.supported_bond_types.join(', ')} · modes {caps.batch_modes.join(', ')} · policies {caps.error_policies.join(', ')} ·
            limits {Object.entries(caps.prototype_limits).map(([k, n]) => `${k}=${n}`).join(', ')}
          </div>
        </div>
      ) : null}

      {!validation.loading && !v ? <EmptyState title="No validation evidence" /> : null}
    </div>
  );
}
