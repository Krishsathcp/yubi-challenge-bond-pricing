import type { Feedback } from '../utils/compatibility';
import { Field } from './Field';
import type {
  Bond,
  BondType,
  BusinessDayConvention,
  CouponFrequency,
  DayCountConvention,
  FixedRateBond,
  FloatingRateBond,
  StubConvention,
  ZeroCouponBond,
} from '../api/types';

const DAY_COUNTS: DayCountConvention[] = ['ACT/360', 'ACT/365F', 'ACT/ACT ISDA', 'ACT/ACT ICMA', '30U/360', '30E/360'];
const BUSINESS_DAYS: BusinessDayConvention[] = ['UNADJUSTED', 'FOLLOWING', 'MODIFIED_FOLLOWING', 'PRECEDING', 'MODIFIED_PRECEDING'];
const FREQUENCIES: CouponFrequency[] = ['ANNUAL', 'SEMIANNUAL', 'QUARTERLY', 'MONTHLY', 'ZERO'];
const COUPON_FREQUENCIES: CouponFrequency[] = ['ANNUAL', 'SEMIANNUAL', 'QUARTERLY', 'MONTHLY'];
const BOND_TYPES: BondType[] = ['FIXED_RATE', 'ZERO_COUPON', 'FLOATING_RATE'];
const CALENDARS = ['SYNTH_USD', 'SYNTH_INR', 'SYNTH_EUR', 'WEEKENDS_ONLY'];

/** Convert between bond types, preserving common fields and supplying FRN defaults. */
export function convertBondType(bond: Bond, type: BondType): Bond {
  const base = {
    bond_id: bond.bond_id,
    currency: bond.currency,
    face_value: bond.face_value,
    issue_date: bond.issue_date,
    maturity_date: bond.maturity_date,
    redemption_factor: bond.redemption_factor ?? '1',
    day_count: bond.day_count,
    business_day: bond.business_day,
    calendar_id: bond.calendar_id,
    settlement_lag: bond.settlement_lag,
    end_of_month: bond.end_of_month ?? false,
    stub_convention: bond.stub_convention ?? 'NONE',
    dated_date: bond.dated_date ?? null,
    first_coupon_date: bond.first_coupon_date ?? null,
    penultimate_coupon_date: bond.penultimate_coupon_date ?? null,
  };
  if (type === 'FIXED_RATE') {
    const fixed = bond as FixedRateBond;
    return {
      ...base,
      bond_type: 'FIXED_RATE',
      coupon_rate: fixed.coupon_rate ?? '0.05',
      coupon_frequency: fixed.coupon_frequency ?? 'ZERO',
    };
  }
  if (type === 'ZERO_COUPON') {
    const zero: ZeroCouponBond = { ...base, bond_type: 'ZERO_COUPON', coupon_frequency: 'ZERO' };
    return zero;
  }
  const frn = bond as FloatingRateBond;
  return {
    ...base,
    bond_type: 'FLOATING_RATE',
    coupon_frequency: frn.coupon_frequency ?? 'ZERO',
    reference_index: frn.reference_index ?? (bond.currency === 'INR' ? 'SYNTH_MIBOR_3M' : 'SYNTH_SOFR_3M'),
    spread: frn.spread ?? '0.0125',
    reset_frequency: frn.reset_frequency ?? 'ZERO',
    fixing_lag: frn.fixing_lag ?? 2,
    fixing_calendar_id: frn.fixing_calendar_id ?? bond.calendar_id,
    reset_convention: frn.reset_convention ?? 'MODIFIED_FOLLOWING',
    floor_rate: frn.floor_rate ?? null,
    cap_rate: frn.cap_rate ?? null,
  };
}

export function BondForm({ bond, issues = [], stubOptions, stubPending, stubIssue, onChange, disabled }: { bond: Bond; issues?: Feedback[]; stubOptions: readonly StubConvention[]; stubPending: boolean; stubIssue?: string | null; onChange: (bond: Bond) => void; disabled?: boolean }) {
  const update = (key: string, value: unknown) => {
    const changed = { ...bond, [key]: value } as Bond;
    if (changed.bond_type === 'FLOATING_RATE' && key === 'coupon_frequency' && changed.reset_frequency !== value) {
      changed.reset_frequency = 'ZERO';
    }
    onChange(changed);
  };
  const isFixed = bond.bond_type === 'FIXED_RATE';
  const error = (field: string) => issues.find((issue) => issue.field === field)?.message;
  const isFrn = bond.bond_type === 'FLOATING_RATE';

  return (
    <div className="bond-form">
      <fieldset disabled={disabled}>
        <legend>Instrument</legend>
        <div className="form-grid">
          <Field label="Bond identifier" help="Unique synthetic ID; duplicates are allowed in batch but not meaningful here.">
            <input value={bond.bond_id} onChange={(e) => update('bond_id', e.target.value)} required />
          </Field>
          <Field label="Bond type" help="Selects the schema sent to the backend.">
            <select value={bond.bond_type} onChange={(e) => onChange(convertBondType(bond, e.target.value as BondType))}>
              {BOND_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </Field>
          <Field error={error('currency')} label="Currency" unit="ISO-like code" help="Backend matches a synthetic discount/projection curve per currency.">
            <input value={bond.currency} onChange={(e) => update('currency', e.target.value)} required />
          </Field>
          <Field error={error('face_value')} label="Face value" unit="currency" help="Principal in currency units; sent as a decimal string.">
            <input inputMode="decimal" value={bond.face_value} onChange={(e) => update('face_value', e.target.value)} required />
          </Field>
          <Field error={error('redemption_factor')} label="Redemption factor" unit="× face" help="Redemption as a fraction of face (1 = 100%).">
            <input inputMode="decimal" value={bond.redemption_factor ?? '1'} onChange={(e) => update('redemption_factor', e.target.value)} />
          </Field>
          <Field error={error('issue_date')} label="Issue date" help="ISO calendar date.">
            <input type="date" value={bond.issue_date} onChange={(e) => update('issue_date', e.target.value)} required />
          </Field>
          <Field error={error('maturity_date')} label="Maturity date" help="ISO calendar date; must be after issue date.">
            <input type="date" value={bond.maturity_date} onChange={(e) => update('maturity_date', e.target.value)} required />
          </Field>
        </div>
      </fieldset>

      {isFixed ? (
        <fieldset disabled={disabled}>
          <legend>Fixed-rate coupon</legend>
          <div className="form-grid">
            <Field error={error('coupon_rate')} label="Coupon rate" unit="annual decimal" help="e.g. 0.0525 = 5.25% per annum; sent as a string.">
              <input inputMode="decimal" value={(bond as FixedRateBond).coupon_rate} onChange={(e) => update('coupon_rate', e.target.value)} required />
            </Field>
            <Field error={error('coupon_frequency')} label="Coupon frequency" help="Coupon payments per year.">
              <select value={(bond as FixedRateBond).coupon_frequency} onChange={(e) => update('coupon_frequency', e.target.value)}>
                <option value="" disabled>Select coupon frequency</option>{COUPON_FREQUENCIES.map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            </Field>
          </div>
        </fieldset>
      ) : null}

      {isFrn ? (
        <fieldset disabled={disabled}>
          <legend>Floating-rate (FRN)</legend>
          <div className="form-grid">
            <Field error={error('coupon_frequency')} label="Coupon frequency" help="Coupon payment frequency.">
              <select value={(bond as FloatingRateBond).coupon_frequency === 'ZERO' ? '' : (bond as FloatingRateBond).coupon_frequency} onChange={(e) => update('coupon_frequency', e.target.value)}>
                <option value="" disabled>Select coupon frequency</option>{COUPON_FREQUENCIES.map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            </Field>
            <Field error={error('reference_index')} label="Reference index" help="Synthetic projection-curve index, e.g. SYNTH_SOFR_3M.">
              <input value={(bond as FloatingRateBond).reference_index} onChange={(e) => update('reference_index', e.target.value)} required />
            </Field>
            <Field error={error('spread')} label="Spread" unit="annual decimal" help="Margin over the reference rate; sent as a string.">
              <input inputMode="decimal" value={(bond as FloatingRateBond).spread} onChange={(e) => update('spread', e.target.value)} required />
            </Field>
            <Field error={error('reset_frequency')} label="Reset frequency" help="Reset/reset-in-advance frequency.">
              <select value={bond.coupon_frequency === 'ZERO' || (bond as FloatingRateBond).reset_frequency !== bond.coupon_frequency ? '' : bond.coupon_frequency} onChange={(e) => update('reset_frequency', e.target.value)}>
                <option value="" disabled>Select reset frequency</option>{bond.coupon_frequency !== 'ZERO' ? <option value={bond.coupon_frequency}>{bond.coupon_frequency}</option> : null}
              </select>
            </Field>
            <Field error={error('fixing_lag')} label="Fixing lag" unit="business days" help="Days before reset that the fixing is observed.">
              <input type="number" min={0} step={1} value={Number.isNaN((bond as FloatingRateBond).fixing_lag) ? '' : (bond as FloatingRateBond).fixing_lag} onChange={(e) => update('fixing_lag', e.target.valueAsNumber)} />
            </Field>
            <Field label="Fixing calendar" help="Calendar for fixing-date rolls.">
              <select value={(bond as FloatingRateBond).fixing_calendar_id} onChange={(e) => update('fixing_calendar_id', e.target.value)}>
                {uniqueCalendars((bond as FloatingRateBond).fixing_calendar_id).map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </Field>
            <Field label="Reset convention" help="Business-day roll for reset dates.">
              <select value={(bond as FloatingRateBond).reset_convention ?? 'MODIFIED_FOLLOWING'} onChange={(e) => update('reset_convention', e.target.value)}>
                {BUSINESS_DAYS.map((b) => <option key={b} value={b}>{b}</option>)}
              </select>
            </Field>
            <Field error={error('floor_rate')} label="Floor rate" unit="annual decimal" help="Optional lower bound on the applied coupon rate; empty = none.">
              <input inputMode="decimal" value={(bond as FloatingRateBond).floor_rate ?? ''} onChange={(e) => update('floor_rate', e.target.value === '' ? null : e.target.value)} />
            </Field>
            <Field error={error('cap_rate')} label="Cap rate" unit="annual decimal" help="Optional upper bound on the applied coupon rate; empty = none.">
              <input inputMode="decimal" value={(bond as FloatingRateBond).cap_rate ?? ''} onChange={(e) => update('cap_rate', e.target.value === '' ? null : e.target.value)} />
            </Field>
          </div>
        </fieldset>
      ) : null}

      <fieldset disabled={disabled}>
        <legend>Conventions</legend>
        <div className="form-grid">
          <Field label="Day-count convention" help="Accrual fraction convention.">
            <select value={bond.day_count} onChange={(e) => update('day_count', e.target.value)}>
              {DAY_COUNTS.map((d) => <option key={d} value={d}>{d}</option>)}
            </select>
          </Field>
          <Field label="Business-day convention" help="Payment-date adjustment.">
            <select value={bond.business_day} onChange={(e) => update('business_day', e.target.value)}>
              {BUSINESS_DAYS.map((b) => <option key={b} value={b}>{b}</option>)}
            </select>
          </Field>
          <Field label="Calendar" help="Synthetic holiday calendar; coverage 2023–2033.">
            <select value={bond.calendar_id} onChange={(e) => update('calendar_id', e.target.value)}>
              {uniqueCalendars(bond.calendar_id).map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </Field>
          <Field error={error('settlement_lag')} label="Settlement lag" unit="business days" help="Days from valuation to settlement used in schedule construction; context settlement date governs pricing.">
            <input type="number" min={0} step={1} value={Number.isNaN(bond.settlement_lag) ? '' : bond.settlement_lag} onChange={(e) => update('settlement_lag', e.target.valueAsNumber)} />
          </Field>
          <Field label="End of month (EOM)" help="Roll schedule dates to month end when appropriate.">
            <select value={bond.end_of_month ? 'true' : 'false'} onChange={(e) => update('end_of_month', e.target.value === 'true')}>
              <option value="false">false</option>
              <option value="true">true</option>
            </select>
          </Field>
          {bond.bond_type !== 'ZERO_COUPON' || stubIssue || (bond.stub_convention && bond.stub_convention !== 'NONE') ? <Field error={stubIssue ?? error('stub_convention')} label="Stub convention" help={stubPending ? 'Checking contractual grid…' : 'Choices reflect the contractual grid verified by the engine.'}>
            <select disabled={stubPending} value={bond.stub_convention && stubOptions.includes(bond.stub_convention) ? bond.stub_convention : ''} onChange={(e) => update('stub_convention', e.target.value)}>
              <option value="" disabled>{stubPending ? 'Checking contractual grid…' : stubOptions.length ? 'Select stub convention' : 'No compatible stubs'}</option>{stubOptions.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </Field> : null}
        </div>
      </fieldset>

      <fieldset disabled={disabled}>
        <legend>Optional coupon dates</legend>
        <div className="form-grid">
          <Field error={error('dated_date')} label="Dated date" help="Override accrual start; empty = use issue date.">
            <input type="date" value={bond.dated_date ?? ''} onChange={(e) => update('dated_date', e.target.value === '' ? null : e.target.value)} />
          </Field>
          {bond.bond_type !== 'ZERO_COUPON' || bond.first_coupon_date ? <Field error={error('first_coupon_date')} label="First coupon date" help="Explicit first coupon date; empty = derived.">
            <input type="date" value={bond.first_coupon_date ?? ''} onChange={(e) => update('first_coupon_date', e.target.value === '' ? null : e.target.value)} />
          </Field> : null}
          {bond.bond_type !== 'ZERO_COUPON' || bond.penultimate_coupon_date ? <Field error={error('penultimate_coupon_date')} label="Penultimate coupon date" help="Explicit penultimate coupon date; empty = derived.">
            <input type="date" value={bond.penultimate_coupon_date ?? ''} onChange={(e) => update('penultimate_coupon_date', e.target.value === '' ? null : e.target.value)} />
          </Field> : null}
        </div>
      </fieldset>
    </div>
  );
}

function uniqueCalendars(current: string): string[] {
  return Array.from(new Set([...CALENDARS, current])).filter(Boolean);
}

export { DAY_COUNTS, BUSINESS_DAYS, FREQUENCIES };
