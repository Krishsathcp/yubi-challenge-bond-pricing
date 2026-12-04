import { downloadCsv, downloadJson } from '../utils/download';
import type { portfolioTemplates } from '../utils/portfolioTemplates';

export function PortfolioFormat({ templates }: { templates: ReturnType<typeof portfolioTemplates> }) {
  const ready = templates.bonds.length === 3;
  return <>
    <div className="badge-row">
      <button type="button" className="btn btn--small" disabled={!ready} onClick={() => downloadJson('portfolio-template.json', { bonds: templates.bonds })}>Download sample JSON</button>
      <button type="button" className="btn btn--small" disabled={!ready} onClick={() => downloadCsv('portfolio-template.csv', templates.csv)}>Download sample CSV</button>
    </div>
    <details className="portfolio-format">
      <summary>View file format</summary>
      <p>Upload a UTF-8 JSON array or an object with a <code>bonds</code> array, or a UTF-8 CSV with one bond per row. Each request allows up to 5,000 positions and 10 MiB total, including JSON encoding and market data. A file under 10 MiB can still exceed the request cap.</p>
      <dl>
        <dt>Required for all bonds</dt>
        <dd><code>bond_type, bond_id, currency, face_value, issue_date, maturity_date, day_count, business_day, calendar_id, settlement_lag</code>. Currency is a three-letter uppercase code. Dates use YYYY-MM-DD. Lags are nonnegative integers. Use a calendar and currency available for the market snapshot.</dd>
        <dt>By bond type</dt>
        <dd><code>FIXED_RATE</code> requires <code>coupon_rate</code> and <code>coupon_frequency</code>. <code>ZERO_COUPON</code> uses <code>ZERO</code> and no coupon rate. <code>FLOATING_RATE</code> requires <code>coupon_frequency, reference_index, spread, reset_frequency, fixing_lag, fixing_calendar_id</code>. Coupon and reset frequencies must match. CSV requires the coupon frequency header. JSON zero-coupon frequency defaults to <code>ZERO</code>.</dd>
        <dt>Optional</dt>
        <dd><code>redemption_factor</code> defaults to 1, <code>end_of_month</code> to false, and <code>stub_convention</code> to <code>NONE</code>. Optional dates are <code>dated_date, first_coupon_date, penultimate_coupon_date</code>, with first and penultimate coupon dates for coupon bonds only. FRNs may set <code>floor_rate, cap_rate, reset_convention</code>, with the reset convention defaulting to <code>MODIFIED_FOLLOWING</code>. Leave inapplicable cells blank or omit those JSON fields.</dd>
        <dt>Accepted conventions</dt>
        <dd>Day counts are ACT/360, ACT/365F, ACT/ACT ISDA, ACT/ACT ICMA, 30U/360, and 30E/360. Rolls are UNADJUSTED, FOLLOWING, MODIFIED_FOLLOWING, PRECEDING, and MODIFIED_PRECEDING. Frequencies are ANNUAL, SEMIANNUAL, QUARTERLY, MONTHLY, and ZERO (zero-coupon only). Stubs are NONE, SHORT_FRONT, LONG_FRONT, SHORT_BACK, and LONG_BACK.</dd>
        <dt>Decimal precision</dt>
        <dd>Quote financial decimals in JSON, for example <code>"0.0525"</code> for a 5.25% coupon. Use decimal text without currency signs or separators in CSV. JSON uses true/false booleans and CSV uses true/false text. Avoid spreadsheet rounding when saving the CSV.</dd>
      </dl>
      {ready && <>
        <h4>JSON example</h4><pre>{JSON.stringify({ bonds: templates.bonds }, null, 2)}</pre>
        <h4>CSV header and example rows</h4><pre>{templates.csv}</pre>
      </>}
    </details>
  </>;
}
