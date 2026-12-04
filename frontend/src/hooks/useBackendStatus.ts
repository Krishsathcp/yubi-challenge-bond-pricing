import { useCallback, useEffect, useRef, useState } from 'react';
import { getHealth } from '../api/client';
import type { HealthResponse } from '../api/types';

export interface BackendStatus {
  state: 'connecting' | 'connected' | 'offline';
  health: HealthResponse | null;
  lastChecked: Date | null;
  refresh: () => void;
}

const POLL_MS = 30_000;
const REQUEST_TIMEOUT_MS = 5_000;
const visible = () => document.visibilityState !== 'hidden';

/** Probe health only. Financial requests are never replayed here. */
export function useBackendStatus(): BackendStatus {
  const [state, setState] = useState<BackendStatus['state']>('connecting');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [lastChecked, setLastChecked] = useState<Date | null>(null);
  const refreshRef = useRef<() => void>(() => {});
  const refresh = useCallback(() => refreshRef.current(), []);

  useEffect(() => {
    let active = true;
    let failures = 0;
    let current: AbortController | undefined;
    let next: ReturnType<typeof setTimeout> | undefined;

    async function probe() {
      if (!active || current || !visible()) return;
      clearTimeout(next);
      const controller = new AbortController();
      current = controller;
      const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
      try {
        const result = await getHealth({ signal: controller.signal });
        if (!active) return;
        if (result.status !== 'ok' || controller.signal.aborted) throw new Error('Health unavailable');
        failures = 0;
        setState('connected');
        setHealth(result);
      } catch {
        if (!active) return;
        failures = Math.min(failures + 1, 6);
        setState('offline');
        setHealth(null);
      } finally {
        clearTimeout(timeout);
        current = undefined;
        if (active) {
          setLastChecked(new Date());
          if (visible()) {
            next = setTimeout(probe, failures ? Math.min(POLL_MS, 1000 * 2 ** (failures - 1)) : POLL_MS);
          }
        }
      }
    }

    const wake = () => {
      clearTimeout(next);
      if (visible()) void probe();
    };
    refreshRef.current = wake;
    document.addEventListener('visibilitychange', wake);
    window.addEventListener('online', wake);
    void probe();
    return () => {
      active = false;
      clearTimeout(next);
      current?.abort();
      refreshRef.current = () => {};
      document.removeEventListener('visibilitychange', wake);
      window.removeEventListener('online', wake);
    };
  }, []);

  return { state, health, lastChecked, refresh };
}
