import { useCallback, useEffect, useRef, useState } from 'react';
import { isApiError } from '../api/errors';

export interface AsyncState<T> {
  data: T | null;
  error: unknown;
  loading: boolean;
  /** Re-run the request. */
  reload: () => void;
}

/**
 * Run an async function with request cancellation (AbortController) and
 * stale-response protection: only the latest invocation may update state.
 */
export function useAsync<T>(fn: (signal: AbortSignal) => Promise<T>, deps: readonly unknown[]): AsyncState<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [nonce, setNonce] = useState(0);
  const fnRef = useRef(fn);

  const reload = useCallback(() => setNonce((n) => n + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    fnRef.current = fn;
    setLoading(true);
    setError(null);
    fnRef
      .current(controller.signal)
      .then((result) => {
        if (!active || controller.signal.aborted) return;
        setData(result);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (!active || controller.signal.aborted) return;
        if (isApiError(err) && err.isAborted) return;
        setError(err);
        setLoading(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce]);

  return { data, error, loading, reload };
}
