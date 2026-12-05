import { useLayoutEffect, useMemo, useRef, useState } from 'react';

interface Calculation<T> {
  input: object;
  result: T | null;
  error: unknown;
  loading: boolean;
}

export function useCalculation<T>(input: unknown) {
  const identity = useMemo(() => ({ input }), [input]);
  const [state, setState] = useState<Calculation<T> | null>(null);
  const current = useRef<AbortController | null>(null);

  useLayoutEffect(() => () => {
    current.current?.abort();
    current.current = null;
  }, [identity]);

  async function calculate(request: (signal: AbortSignal) => Promise<T>) {
    current.current?.abort();
    const controller = new AbortController();
    current.current = controller;
    setState({ input: identity, result: null, error: null, loading: true });
    try {
      const result = await request(controller.signal);
      if (!controller.signal.aborted) setState({ input: identity, result, error: null, loading: false });
    } catch (error) {
      if (!controller.signal.aborted) setState({ input: identity, result: null, error, loading: false });
    } finally {
      if (current.current === controller) current.current = null;
    }
  }

  const visible = state?.input === identity ? state : null;
  return { result: visible?.result ?? null, error: visible?.error ?? null, loading: visible?.loading ?? false, calculate };
}
