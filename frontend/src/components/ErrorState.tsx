import { CircleAlert } from 'lucide-react';
import { describeApiError, isApiError } from '../api/errors';

function correction(message: string, code: string | undefined): string | null {
  if (message.includes('Declared stub has no partial period')) return 'Choose NONE for a regular schedule, or review the contractual dates and coupon frequency.';
  if (message.includes('coupon_date disagrees')) return 'Review the explicit coupon dates, frequency, end-of-month setting, and stub.';
  if (code === 'MISSING_HISTORICAL_FIXING') return 'Provide the required historical observation in the market snapshot.';
  if (code === 'MISSING_MARKET_CURVE') return 'Select a market snapshot with the required discount or projection curve.';
  if (code === 'UNSUPPORTED_CONVENTION') return 'Review the selected day-count, compounding, and instrument conventions.';
  return null;
}

export function ErrorState({ error, title = 'Something went wrong', onRetry }: { error: unknown; title?: string; onRetry?: () => void }) {
  const api = isApiError(error) ? error : null;
  const transient = api?.kind === 'network' || (api != null && (api.status >= 500 || api.status === 429));
  const server = api != null && api.status >= 500;
  const message = server
    ? 'Service temporarily unavailable.'
    : api?.message ?? describeApiError(error);
  const guidance = server ? 'Check the local evaluator and try again.' : correction(message, api?.errorCode);

  return (
    <div className="state-block state-block--error error-panel" role="alert">
      <div className="error-title"><CircleAlert size={18} aria-hidden="true" /><strong>{title}</strong></div>
      <p className="error-message">{message}</p>
      {guidance ? <p className="error-guidance">{guidance}</p> : null}
      {api && (api.field || api.bondId || api.position !== null) ? (
        <dl className="error-meta">
          {api.field ? <div><dt>Field</dt><dd>{api.field}</dd></div> : null}
          {api.bondId ? <div><dt>Bond</dt><dd>{api.bondId}</dd></div> : null}
          {api.position !== null ? <div><dt>Position</dt><dd>{api.position}</dd></div> : null}
        </dl>
      ) : null}
      {api ? <span className="error-code">{api.errorCode}{api.status ? ` · HTTP ${api.status}` : ''}</span> : null}
      {onRetry && transient ? <button type="button" className="btn btn--small" onClick={onRetry}>Retry</button> : null}
    </div>
  );
}
