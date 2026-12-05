import { useCallback, useEffect, useMemo, useState } from 'react';
import { Download, RefreshCw } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { postCashflows, postPrice, validateInputs } from '../api/client';
import type { CashFlowsResponse, PriceResponse } from '../api/types';
import { CashFlowTable } from '../components/CashFlowTable';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { LoadingState } from '../components/LoadingState';
import { PageHeader } from '../components/PageHeader';
import { StatCard } from '../components/StatCard';
import { SyntheticBanner } from '../components/SyntheticBanner';
import { useWorkspace } from '../hooks/WorkspaceContext';
import { bondFeedback, marketIssue } from '../utils/compatibility';
import { toChartNumber } from '../utils/decimal';
import { downloadCsv, downloadJson } from '../utils/download';
import { cashFlowsToCsv, presentValuesToCsv } from '../utils/exportData';

interface CashFlowData {
  cashflows: CashFlowsResponse;
  priced: PriceResponse;
}

export function CashFlowExplorerPage() {
  const ws = useWorkspace();
  const [data, setData] = useState<CashFlowData | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);
  const [nonce, setNonce] = useState(0);

  const bond = ws.selectedBond;
  const market = ws.market;
  const context = ws.context;
  const inputIssue = marketIssue(market, context) ?? (bond ? bondFeedback(bond, context)[0]?.message : null);

  const load = useCallback(async (signal: AbortSignal) => {
    if (!bond || !market || !context) return;
    await validateInputs({ bonds: [bond], check_schedules: true }, { signal });
    const cashflows = await postCashflows({ bond, market, context }, { signal });
    const priced = await postPrice({ bond, market, context, include_details: true }, { signal });
    return { cashflows, priced };
  }, [bond, market, context]);

  useEffect(() => {
    setData(null);
    setError(null);
    setLoading(false);
    if (!bond || !market || !context || inputIssue) return;
    const controller = new AbortController();
    let active = true;
    setLoading(true);
    load(controller.signal)
      .then((res) => { if (active && res) setData(res); })
      .catch((err: unknown) => { if (active) { setError(err); setData(null); } })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; controller.abort(); };
  }, [bond, market, context, load, inputIssue, nonce]);

  const chartData = useMemo(() => {
    const flows = data?.cashflows.cash_flows ?? [];
    return flows.map((f, i) => ({
      key: `${f.payment_date}#${i}`,
      date: f.payment_date,
      coupon: f.flow_type === 'COUPON' ? (toChartNumber(f.amount) ?? 0) : 0,
      principal: f.flow_type === 'PRINCIPAL' ? (toChartNumber(f.amount) ?? 0) : 0,
    }));
  }, [data]);

  const flows = data?.cashflows.cash_flows ?? [];
  const couponCount = flows.filter((f) => f.flow_type === 'COUPON').length;
  const principalCount = flows.filter((f) => f.flow_type === 'PRINCIPAL').length;
  const observedCount = flows.filter((f) => f.rate_provenance === 'OBSERVED').length;
  const projectedCount = flows.filter((f) => f.rate_provenance === 'PROJECTED').length;

  return (
    <div className="page">
      <PageHeader
        title="Cash Flow Explorer"
        subtitle="Eligible undiscounted obligations from POST /cashflows, merged with discounted present values and accruals from POST /price (include_details). Fields adapt to the actual API response."
        actions={
          <div className="badge-row">
            <select value={bond?.bond_id ?? ''} onChange={(e) => ws.setSelectedBondId(e.target.value)} aria-label="Select bond">
              {ws.bonds.map((b) => <option key={b.bond_id} value={b.bond_id}>{b.bond_id}</option>)}
            </select>
            <button className="btn btn--small" type="button" onClick={() => setNonce((n) => n + 1)}><RefreshCw size={14} /> Reload</button>
          </div>
        }
      />
      <SyntheticBanner provenance={ws.provenance} />
      {inputIssue ? <p role="alert" className="field-error">{inputIssue}</p> : null}

      {ws.samplesError ? <ErrorState error={ws.samplesError} title="Could not load samples" onRetry={ws.reloadSamples} /> : null}
      {loading ? <LoadingState label="Generating cash flows…" /> : null}
      {error ? <ErrorState error={error} title="Cash-flow request failed" onRetry={() => setNonce((n) => n + 1)} /> : null}

      {data && !inputIssue ? (
        <>
          <div className="stat-grid">
            <StatCard label="Eligible cash flows" value={data.cashflows.eligible_count} hint={`reported ${data.cashflows.eligible_count}`} />
            <StatCard label="Coupon flows" value={couponCount} />
            <StatCard label="Principal flows" value={principalCount} />
            <StatCard label="Observed rate provenance" value={observedCount} hint="FRN observed fixings" />
            <StatCard label="Projected rate provenance" value={projectedCount} hint="FRN projected resets" />
            <StatCard label="PV rows" value={data.priced.result.present_values?.length ?? 0} hint="discounted" />
            <StatCard label="Accrual rows" value={data.priced.result.accruals?.length ?? 0} />
            <StatCard label="Currency" value={data.cashflows.currency} />
            <StatCard label="Settlement" value={data.cashflows.settlement_date ?? '—'} />
          </div>

          <div className="panel">
            <h2>Cash-flow timeline · coupon vs principal</h2>
            <p className="muted small">Bars show backend Decimal amounts converted to numbers for pixels only. Currency {data.cashflows.currency}.</p>
            <div className="chart-box">
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="date" stroke="var(--text-dim)" fontSize="var(--type-note)" />
                  <YAxis stroke="var(--text-dim)" fontSize="var(--type-note)" />
                  <Tooltip contentStyle={{ background: 'var(--panel-2)', border: '1px solid var(--border)' }} />
                  <Legend />
                  <Bar dataKey="coupon" name="Coupon" fill="var(--accent)" />
                  <Bar dataKey="principal" name="Principal" fill="var(--teal)" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="panel">
            <div className="panel-header-row">
              <h2>Detailed cash-flow table</h2>
              <div className="badge-row">
                <button className="btn btn--small" type="button" onClick={() => downloadCsv(`${data.cashflows.bond_id}-cashflows.csv`, cashFlowsToCsv(flows))}><Download size={14} /> CSV flows</button>
                <button className="btn btn--small" type="button" onClick={() => downloadCsv(`${data.cashflows.bond_id}-present-values.csv`, presentValuesToCsv(data.priced.result.present_values ?? []))}><Download size={14} /> CSV PV</button>
                <button className="btn btn--small" type="button" onClick={() => downloadJson(`${data.cashflows.bond_id}-cashflows.json`, data)}><Download size={14} /> JSON</button>
              </div>
            </div>
            <CashFlowTable
              flows={flows}
              presentValues={data.priced.result.present_values}
              accruals={data.priced.result.accruals}
              settlementDate={data.cashflows.settlement_date}
            />
          </div>

          <p className="muted small">
            FRN observed vs projected provenance comes from <code>rate_provenance</code>; frozen-cash-flow sensitivity applies for risk. No historical or projected fields are invented.
          </p>
        </>
      ) : null}

      {!loading && !error && !data && !inputIssue ? <EmptyState title="No cash flows" detail="Select a sample bond; eligible obligations are generated by the backend." /> : null}
    </div>
  );
}
