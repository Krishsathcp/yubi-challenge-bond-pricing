import type { Accrual, CashFlow, PresentValue } from '../api/types';

export interface CashFlowTableProps {
  flows: CashFlow[];
  presentValues?: PresentValue[] | null;
  accruals?: Accrual[] | null;
  settlementDate?: string | null;
}

function pvFor(flow: CashFlow, index: number, pvs?: PresentValue[] | null): PresentValue | null {
  if (!pvs) return null;
  // Present values are emitted in the same order as flows; match by identity then position.
  const direct = pvs.find(
    (pv) => pv.cash_flow.payment_date === flow.payment_date && pv.cash_flow.flow_type === flow.flow_type && pv.cash_flow.amount === flow.amount,
  );
  return direct ?? pvs[index] ?? null;
}

export function CashFlowTable({ flows, presentValues, accruals, settlementDate }: CashFlowTableProps) {
  return (
    <div className="table-scroll">
      <table className="data-table cashflow-table">
        <thead>
          <tr>
            <th>#</th>
            <th>Type</th>
            <th>Accrual start</th>
            <th>Accrual end</th>
            <th>Contractual pay date</th>
            <th>Adjusted pay date</th>
            <th className="num">Year fraction</th>
            <th className="num">Coupon rate (annual dec.)</th>
            <th className="num">Ref. rate</th>
            <th>Provenance</th>
            <th>Fixing date</th>
            <th className="num">Amount ({flows[0]?.currency ?? ''})</th>
            {presentValues ? <>
              <th className="num">Discount factor</th>
              <th className="num">Settlement DF</th>
              <th className="num">Effective DF</th>
              <th className="num">Present value</th>
            </> : null}
            <th>Settlement eligible</th>
          </tr>
        </thead>
        <tbody>
          {flows.map((f, i) => {
            const pv = pvFor(f, i, presentValues);
            const eligible = settlementDate ? f.payment_date > settlementDate : true;
            return (
              <tr key={`${f.payment_date}-${f.flow_type}-${i}`}>
                <td className="num">{f.period?.sequence ?? i + 1}</td>
                <td><span className={`badge badge--${f.flow_type === 'PRINCIPAL' ? 'principal' : 'coupon'}`}>{f.flow_type}</span></td>
                <td>{f.period?.accrual_start ?? '—'}</td>
                <td>{f.period?.accrual_end ?? '—'}</td>
                <td>{f.contractual_date}</td>
                <td>{f.payment_date}</td>
                <td className="num raw" title={f.period?.year_fraction ?? ''}>{f.period?.year_fraction ?? '—'}</td>
                <td className="num raw" title={f.coupon_rate ?? ''}>{f.coupon_rate ?? '—'}</td>
                <td className="num raw" title={f.reference_rate ?? ''}>{f.reference_rate ?? '—'}</td>
                <td>{f.rate_provenance ? <span className={`badge badge--${f.rate_provenance === 'OBSERVED' ? 'ok' : 'info'}`}>{f.rate_provenance}</span> : <span className="muted">—</span>}</td>
                <td>{f.period?.fixing_date ?? '—'}</td>
                <td className="num raw" title={f.amount}>{f.amount}</td>
                {pv ? <>
                  <td className="num raw" title={pv.payment_discount_factor}>{pv.payment_discount_factor}</td>
                  <td className="num raw" title={pv.settlement_discount_factor ?? ''}>{pv.settlement_discount_factor ?? '—'}</td>
                  <td className="num raw" title={pv.effective_discount_factor}>{pv.effective_discount_factor}</td>
                  <td className="num raw" title={pv.present_value}>{pv.present_value}</td>
                </> : null}
                <td>{eligible ? <span className="badge badge--ok">eligible</span> : <span className="badge badge--warn">ineligible</span>}</td>
              </tr>
            );
          })}
        </tbody>
      </table>

      {accruals && accruals.length > 0 ? (
        <>
          <h3 className="subsection">Accrued interest breakdown</h3>
          <table className="data-table">
            <thead>
              <tr><th>Payment date</th><th>Earned through</th><th className="num">Year fraction</th><th className="num">Accrued amount</th><th>Type</th></tr>
            </thead>
            <tbody>
              {accruals.map((a, i) => (
                <tr key={i}>
                  <td>{a.cash_flow.payment_date}</td>
                  <td>{a.earned_through}</td>
                  <td className="num raw">{a.year_fraction}</td>
                  <td className="num raw">{a.amount}</td>
                  <td>{a.cash_flow.flow_type}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      ) : null}
    </div>
  );
}
