import { useEffect, useMemo, useState } from 'react';
import { Download, Play, RotateCcw, ArrowRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { postPrice, validateInputs } from '../api/client';
import type { Bond, CompoundingConvention, DayCountConvention, PriceResponse, PricingMethod } from '../api/types';
import { BondForm } from '../components/BondForm';
import { ContextEditor } from '../components/ContextEditor';
import { ErrorState } from '../components/ErrorState';
import { Field } from '../components/Field';
import { LoadingState } from '../components/LoadingState';
import { PageHeader } from '../components/PageHeader';
import { PriceResultCard } from '../components/PriceResult';
import { SyntheticBanner } from '../components/SyntheticBanner';
import { useStubCompatibility } from '../hooks/useStubCompatibility';
import { useCalculation } from '../hooks/useCalculation';
import { useWorkspace } from '../hooks/WorkspaceContext';
import { bondFeedback, GENERIC_YIELD_BASES, ICMA_YIELD_HELP, marketIssue, yieldIssue } from '../utils/compatibility';
import { downloadCsv, downloadJson } from '../utils/download';
import { priceViewToCsv } from '../utils/exportData';

const COMPOUNDING: CompoundingConvention[] = ['SIMPLE', 'PERIODIC', 'CONTINUOUS'];

export function BondPricingPage() {
  const ws = useWorkspace();
  const context = ws.context;
  const [draft, setDraft] = useState<Bond | null>(null);
  const [original, setOriginal] = useState<Bond | null>(null);
  const [method, setMethod] = useState<PricingMethod | ''>('MARKET_CURVE');
  const [annualYield, setAnnualYield] = useState('0.05');
  const [yieldDayCount, setYieldDayCount] = useState<DayCountConvention>('ACT/365F');
  const [yieldCompounding, setYieldCompounding] = useState<CompoundingConvention>('PERIODIC');
  const [compoundingFrequency, setCompoundingFrequency] = useState('2');
  const [discountCurveId, setDiscountCurveId] = useState<string | null>('');
  const [includeDetails, setIncludeDetails] = useState(true);
  const input = useMemo(() => ({ draft, context, market: ws.market, method, annualYield, yieldDayCount, yieldCompounding, compoundingFrequency, discountCurveId, includeDetails }),
    [draft, context, ws.market, method, annualYield, yieldDayCount, yieldCompounding, compoundingFrequency, discountCurveId, includeDetails]);
  const { result, error, loading: submitting, calculate } = useCalculation<PriceResponse>(input);


  // Selected sample bond -> editable draft.
  const selectedId = ws.selectedBond?.bond_id ?? null;
  useEffect(() => {
    if (!ws.selectedBond) return;
    const clone = { ...structuredClone(ws.selectedBond), stub_convention: ws.selectedBond.stub_convention ?? 'NONE' };
    setDraft(clone);
    setOriginal(clone);
  }, [selectedId, ws.selectedBond]);

  const curveOptions = useMemo(() => {
    if (!ws.market) return [];
    const cur = draft?.currency;
    return ws.market.discount_curves.filter((c) => !cur || c.currency === cur);
  }, [ws.market, draft?.currency]);

  const schedule = useStubCompatibility(draft);
  const marketUnavailable = !!ws.market && !!draft && /^[A-Z]{3}$/i.test(draft.currency.trim()) && !curveOptions.length;
  const activeMethod = marketUnavailable && method === 'MARKET_CURVE' ? '' : method;
  useEffect(() => {
    if (marketUnavailable && method === 'MARKET_CURVE') setMethod('');
  }, [marketUnavailable, method]);
  const curveInvalid = !!discountCurveId && !!ws.market && !curveOptions.some((curve) => curve.curve_id === discountCurveId);
  useEffect(() => {
    if (curveInvalid) setDiscountCurveId(null);
  }, [curveInvalid]);
  const stubInvalid = !!draft && !schedule.pending && !schedule.options.includes(draft.stub_convention ?? 'NONE');
  const stubIssue = schedule.pending ? null : schedule.options.length === 0
    ? 'No stub convention matches the current contractual dates. Review the coupon dates and frequency.'
    : stubInvalid || (draft && draft.stub_convention === undefined)
      ? 'Select a stub convention that matches the contractual grid.'
      : null;
  useEffect(() => {
    if (stubInvalid) setDraft((current) => current && { ...current, stub_convention: undefined });
  }, [stubInvalid]);

  const contextDraft = context;

  const issues = draft ? bondFeedback(draft, contextDraft) : [];
  const pricingIssue = marketIssue(ws.market, contextDraft) ?? (!activeMethod
    ? marketUnavailable ? 'No discount curve is available for this currency. Select explicit yield or change the market inputs.' : 'Select a pricing method.'
    : activeMethod === 'EXPLICIT_YIELD'
    ? yieldIssue(yieldDayCount, yieldCompounding, compoundingFrequency, annualYield)
    : (curveInvalid || discountCurveId === null)
      ? 'Select a discount curve for the current currency, or choose the engine default.'
      : ws.market && draft && curveOptions.length === 0
        ? 'Select a market snapshot with a discount curve for the bond currency.'
        : null);

  async function runPricing() {
    if (!draft || !contextDraft || !activeMethod || submitting || issues.length || pricingIssue || schedule.pending || stubIssue) return;
    await calculate(async (signal) => {
      if (draft !== original) await validateInputs({ bonds: [draft], check_schedules: true }, { signal });
      const payload = activeMethod === 'EXPLICIT_YIELD'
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
      return postPrice(payload, { signal });
    });
  }

  function resetToSample() {
    if (original) {
      setDraft(original);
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
            <button className="btn btn--small" onClick={resetToSample} disabled={submitting} type="button"><RotateCcw size={14} /> Reset to sample</button>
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
              <select disabled={submitting} value={selectedSample?.bond_id ?? ''} onChange={(e) => ws.setSelectedBondId(e.target.value)}>
                {ws.bonds.map((b) => (
                  <option key={b.bond_id} value={b.bond_id}>{b.bond_id} · {b.bond_type} · {b.currency}</option>
                ))}
              </select>
            </Field>
          </div>
          {draft ? <BondForm bond={draft} issues={issues} stubOptions={schedule.options} stubPending={schedule.pending} stubIssue={stubIssue} onChange={setDraft} disabled={submitting} /> : <LoadingState label="Loading sample bonds…" />}

          {contextDraft ? (
            <ContextEditor context={contextDraft} onChange={ws.setContext} disabled={submitting} />
          ) : null}

          <fieldset disabled={submitting}>
            <legend>Pricing method</legend>
            <div className="form-grid">
              <Field label="Method" help="MARKET_CURVE discounts on snapshot curves; EXPLICIT_YIELD prices off a flat annual yield.">
                <select value={activeMethod} onChange={(e) => setMethod(e.target.value as PricingMethod)}>
                  <option value="" disabled>Select pricing method</option>
                  {!marketUnavailable ? <option value="MARKET_CURVE">MARKET_CURVE</option> : null}
                  <option value="EXPLICIT_YIELD">EXPLICIT_YIELD</option>
                </select>
              </Field>
              {activeMethod === 'MARKET_CURVE' ? (
                <Field label="Discount curve" help="Synthetic discount curve for this currency; empty = engine default.">
                  <select value={curveInvalid || discountCurveId === null ? '@select' : discountCurveId} onChange={(e) => setDiscountCurveId(e.target.value)}>
                    <option value="">(engine default)</option>
                    {(curveInvalid || discountCurveId === null) ? <option value="@select" disabled>Select discount curve</option> : null}
                    {curveOptions.map((c) => <option key={c.curve_id} value={c.curve_id}>{c.curve_id}</option>)}
                  </select>
                </Field>
              ) : activeMethod === 'EXPLICIT_YIELD' ? (
                <>
                  <Field label="Annual yield" unit="annual decimal" help="e.g. 0.05 = 5%; sent as a string, not a JS number.">
                    <input inputMode="decimal" value={annualYield} onChange={(e) => setAnnualYield(e.target.value)} />
                  </Field>
                  <Field label="Yield day-count" help={ICMA_YIELD_HELP}>
                    <select value={GENERIC_YIELD_BASES.includes(yieldDayCount) ? yieldDayCount : ''} onChange={(e) => setYieldDayCount(e.target.value as DayCountConvention)}>
                      <option value="" disabled>Select yield day-count</option>{GENERIC_YIELD_BASES.map((d) => <option key={d} value={d}>{d}</option>)}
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
              ) : null}
              <Field label="Include cash-flow details" help="Request present_values and accruals arrays.">
                <select value={includeDetails ? 'true' : 'false'} onChange={(e) => setIncludeDetails(e.target.value === 'true')}>
                  <option value="true">true</option>
                  <option value="false">false</option>
                </select>
              </Field>
            </div>
          </fieldset>


          {issues.length || pricingIssue ? <ul className="diagnostics" aria-label="Pricing corrections">
            {issues.map((issue) => <li key={issue.field}>{issue.message}</li>)}
            {pricingIssue ? <li>{pricingIssue}</li> : null}
          </ul> : null}
          <div className="form-actions">
            <button className="btn btn--primary" onClick={runPricing} disabled={submitting || !draft || !contextDraft || issues.length > 0 || !!pricingIssue || schedule.pending || !!stubIssue} type="button">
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
