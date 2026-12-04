import { describeApiError, isApiError } from '../api/errors';

export function ErrorState({ error, title = 'Something went wrong', onRetry }: { error: unknown; title?: string; onRetry?: () => void }) {
  const api = isApiError(error) ? error : null;
  return (
    <div className="state-block state-block--error" role="alert">
      <div className="error-title">
        <strong>{title}</strong>
        {api ? <span className="error-code">{api.errorCode}{api.status ? ` · HTTP ${api.status}` : ''}</span> : null}
      </div>
      <p className="error-message">{describeApiError(error)}</p>
      {api && (api.field || api.bondId || api.position !== null) ? (
        <dl className="error-meta">
          {api.field ? <div><dt>Field</dt><dd>{api.field}</dd></div> : null}
          {api.bondId ? <div><dt>Bond</dt><dd>{api.bondId}</dd></div> : null}
          {api.position !== null && api.position !== undefined ? <div><dt>Position</dt><dd>{api.position}</dd></div> : null}
        </dl>
      ) : null}
      {onRetry ? (
        <button type="button" className="btn btn--small" onClick={onRetry}>
          Retry
        </button>
      ) : null}
    </div>
  );
}
