import { useEffect, useState } from 'react';
import { getHealth } from '../api/client';
import type { HealthResponse } from '../api/types';

export interface BackendStatus {
  state: 'connecting' | 'connected' | 'offline';
  health: HealthResponse | null;
  lastChecked: Date | null;
  refresh: () => void;
}

/** Poll /api/v1/health once on mount and on demand; no busy loop. */
export function useBackendStatus(): BackendStatus {
  const [state, setState] = useState<BackendStatus['state']>('connecting');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [lastChecked, setLastChecked] = useState<Date | null>(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    getHealth({ signal: controller.signal })
      .then((h) => {
        if (!active) return;
        setHealth(h);
        setState('connected');
        setLastChecked(new Date());
      })
      .catch(() => {
        if (!active) return;
        setState('offline');
        setLastChecked(new Date());
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [nonce]);

  return { state, health, lastChecked, refresh: () => setNonce((n) => n + 1) };
}
