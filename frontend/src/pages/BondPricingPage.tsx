import { useEffect, useMemo, useState } from 'react';
import { Download, Play, RotateCcw, ArrowRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { postPrice } from '../api/client';
import type { Bond, CompoundingConvention, DayCountConvention, PriceResponse, PricingMethod } from '../api/types';
import { BondForm } from '../components/BondForm';
import { ContextEditor } from '../components/ContextEditor';
import { ErrorState } from '../components/ErrorState';
import { Field } from '../components/Field';
import { LoadingState } from '../components/LoadingState';
import { PageHeader } from '../components/PageHeader';
import { PriceResultCard } from '../components/PriceResult';
import { SyntheticBanner } from '../components/SyntheticBanner';
import { useWorkspace } from '../hooks/WorkspaceContext';
import { isValidDecimalString } from '../utils/decimal';
import { downloadCsv, downloadJson } from '../utils/download';
import { priceViewToCsv } from '../utils/exportData';

const COMPOUNDING: CompoundingConvention[] = ['SIMPLE', 'PERIODIC', 'CONTINUOUS'];
const YIELD_DAY_COUNTS: DayCountConvention[] = ['ACT/360', 'ACT/365F', 'ACT/ACT ISDA', 'ACT/ACT ICMA', '30U/360', '30E/360'];

export function BondPricingPage() {
  const ws = useWorkspace();
  const context = ws.context;
  const [draft, setDraft] = useState<Bond | null>(null);
  const [original, setOriginal] = useState<Bond | null>(null);
  const [method, setMethod] = useState<PricingMethod>('MARKET_CURVE');
  const [annualYield, setAnnualYield] = useState('0.05');
  const [yieldDayCount, setYieldDayCount] = useState<DayCountConvention>('ACT/365F');
  const [yieldCompounding, setYieldCompounding] = useState<CompoundingConvention>('PERIODIC');
  const [compoundingFrequency, setCompoundingFrequency] = useState('2');
  const [discountCurveId, setDiscountCurveId] = useState<string>('');
  const [includeDetails, setIncludeDetails] = useState(true);
  const [result, setResult] = useState<PriceResponse | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [submitting, setSubmitting] = useState(false);
  const [clientError, setClientError] = useState<string | null>(null);

  // Selected sample bond -> editable draft.
  const selectedId = ws.selectedBond?.bond_id ?? null;
  useEffect(() => {
    if (!ws.selectedBond) return;
    const clone = structuredClone(ws.selectedBond);
    setDraft(clone);
    setOriginal(structuredClone(ws.selectedBond));
    setResult(null);
    setError(null);
    setClientError(null);
  }, [selectedId, ws.selectedBond]);

  const curveOptions = useMemo(() => {
    if (!ws.market) return [];
    const cur = draft?.currency;
    return ws.market.discount_curves.filter((c) => !cur || c.currency === cur);
  }, [ws.market, draft?.currency]);

  const contextDraft = context;

  async function runPricing() {
    if (!draft || !contextDraft) return;
    setClientError(null);
    // Client-side format sanity only; original strings are forwarded unchanged.
    if (!draft.bond_id.trim()) return setClientError('Bond identifier is required.');
    if (!isValidDecimalString(draft.face_value)) return setClientError('Face value must be a valid decimal string.');
    if (method === 'EXPLICIT_YIELD') {
      if (!isValidDecimalString(annualYield)) return setClientError('Annual yield must be a valid decimal string (annual fraction, e.g. 0.05).');
      if (yieldCompounding === 'PERIODIC') {
        const n = Number(compoundingFrequency);
        if (!Number.isInteger(n) || n < 1 || n > 12) return setClientError('Periodic compounding requires a frequency between 1 and 12.');
      }
    }
    setSubmitting(true);
    setError(null);
    try {
      const payload = method === 'EXPLICIT_YIELD'
        ? {
            bond: draft,
            market: ws.market,
            context: contextDraft,
            annual_yield: annualYield.trim(),
            yield_day_count: yieldDayCount,
            yield_compounding: yieldCompounding,
            compounding_frequency: yieldCompounding === 'PERIODIC' ? Number(compoundingFrequency) : null,
            include_details: includeDetails,
          }
        : {
            bond: draft,
            market: ws.market,
            context: contextDraft,
            discount_curve_id: discountCurveId === '' ? null : discountCurveId,
            include_details: includeDetails,
          };
      const res = await postPrice(payload);
      setResult(res);
    } catch (err) {
      setError(err);
      setResult(null);
    } finally {
      setSubmitting(false);
    }
  }

  function resetToSample() {
    if (original) {
      setDraft(structuredClone(original));
      setResult(null);
      setError(null);
      setClientError(null);
    }
  }

  const selectedSample = ws.selectedBond;

  return (
    <div className="page">
      <PageHeader
        title="Bond Pricing"
        subtitle="Deterministic Decimal pricing against the verified FastAPI engine. All financial inputs stay decimal strings; outputs are backend-authoritative Decimal strings."
        badge={<span className="badge badge--neutral">MARKET_CURVE · EXPLICIT_YIELD</span>}
        actions={
          <div className="badge-row">
            <button className="btn btn--small" onClick={resetToSample} type="button"><RotateCcw size={14} /> Reset to sample</button>
            <Link className="btn btn--small" to="/cashflows"><ArrowRight size={14} /> Cash flows</Link>
          </div>
        }
      />
      <SyntheticBanner provenance={ws.provenance} />

      {ws.samplesError ? <ErrorState error={ws.samplesError} title="Could not load sample data" onRetry={ws.reloadSamples} /> : null}

      <div className="two-col">
        <section className="panel">
          <h2>Instrument</h2>
          <div className="form-grid single">
            <Field label="Load sample bond" help="Any of the ten synthetic sample bonds; edits start from a copy.">
              <select value={selectedSample?.bond_id ?? ''} onChange={(e) => ws.setSelectedBondId(e.target.value)}>
                {ws.bonds.map((b) => (
                  <option key={b.bond_id} value={b.bond_id}>{b.bond_id} · {b.bond_type} · {b.currency}</option>
                ))}
              </select>
            </Field>
          </div>
          {draft ? <BondForm bond={draft} onChange={setDraft} disabled={submitting} /> : <LoadingState label="Loading sample bonds…" />}

          {contextDraft ? (
            <ContextEditor context={contextDraft} onChange={ws.setContext} showYieldConventions={method === 'MARKET_CURVE'} disabled={submitting} />
          ) : null}

          <fieldset disabled={submitting}>
            <legend>Pricing method</legend>
            <div className="form-grid">
              <Field label="Method" help="MARKET_CURVE discounts on snapshot curves; EXPLICIT_YIELD prices off a flat annual yield.">
                <select value={method} onChange={(e) => setMethod(e.target.value as PricingMethod)}>
                  <option value="MARKET_CURVE">MARKET_CURVE</option>
                  <option value="EXPLICIT_YIELD">EXPLICIT_YIELD</option>
                </select>
              </Field>
              {method === 'MARKET_CURVE' ? (
                <Field label="Discount curve" help="Synthetic discount curve for this currency; empty = engine default.">
                  <select value={discountCurveId} onChange={(e) => setDiscountCurveId(e.target.value)}>
                    <option value="">(engine default)</option>
                    {curveOptions.map((c) => <option key={c.curve_id} value={c.curve_id}>{c.curve_id}</option>)}
                  </select>
                </Field>
              ) : (
                <>
                  <Field label="Annual yield" unit="annual decimal" help="e.g. 0.05 = 5%; sent as a string, not a JS number.">
                    <input inputMode="decimal" value={annualYield} onChange={(e) => setAnnualYield(e.target.value)} />
                  </Field>
                  <Field label="Yield day-count" help="Accrual convention for yield.">
                    <select value={yieldDayCount} onChange={(e) => setYieldDayCount(e.target.value as DayCountConvention)}>
                      {YIELD_DAY_COUNTS.map((d) => <option key={d} value={d}>{d}</option>)}
                    </select>
                  </Field>
                  <Field label="Yield compounding" help="Generic time-based convention; not street-yield.">
                    <select value={yieldCompounding} onChange={(e) => setYieldCompounding(e.target.value as CompoundingConvention)}>
                      {COMPOUNDING.map((c) => <option key={c} value={c}>{c}</option>)}
                    </select>
                  </Field>
                  {yieldCompounding === 'PERIODIC' ? (
                    <Field label="Compounding frequency" unit="per year" help="Required for PERIODIC (1–12).">
                      <input type="number" min={1} max={12} step={1} value={compoundingFrequency} onChange={(e) => setCompoundingFrequency(e.target.value)} />
                    </Field>
                  ) : null}
                </>
              )}
              <Field label="Include cash-flow details" help="Request present_values and accruals arrays.">
                <select value={includeDetails ? 'true' : 'false'} onChange={(e) => setIncludeDetails(e.target.value === 'true')}>
                  <option value="true">true</option>
                  <option value="false">false</option>
                </select>
              </Field>
            </div>
          </fieldset>

          {clientError ? <div className="state-block state-block--error" role="alert">{clientError}</div> : null}

          <div className="form-actions">
            <button className="btn btn--primary" onClick={runPricing} disabled={submitting || !draft || !contextDraft} type="button">
              <Play size={15} /> {submitting ? 'Pricing…' : 'Price bond'}
            </button>
          </div>
        </section>

        <section className="panel">
          <h2>Pricing result</h2>
          {submitting ? <LoadingState label="Pricing on backend…" /> : null}
          {error ? <ErrorState error={error} title="Pricing failed" /> : null}
          {!submitting && !error && result ? (
            <>
              <PriceResultCard price={result.result} executionPath={result.execution_path} />
              <div className="badge-row" style={{ marginTop: 12 }}>
                <button className="btn btn--small" type="button" onClick={() => downloadJson(`${result.result.bond_id}-price.json`, result)}><Download size={14} /> JSON</button>
                <button className="btn btn--small" type="button" onClick={() => downloadCsv(`${result.result.bond_id}-price.csv`, priceViewToCsv(result.result))}><Download size={14} /> CSV</button>
              </div>
            </>
          ) : null}
          {!submitting && !error && !result ? <div className="state-block state-block--empty">Edit the instrument and press <strong>Price bond</strong> to request a backend valuation.</div> : null}
          {result?.result.present_values ? (
            <p className="muted small">{result.result.present_values.length} discounted present-value rows returned · see Cash Flow Explorer.</p>
          ) : null}
        </section>
      </div>
    </div>
  );
}
