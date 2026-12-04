import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { getSamples } from '../api/client';
import type { Bond, MarketSnapshot, SamplesResponse, ValuationContext } from '../api/types';

const SELECTED_KEY = 'bondengine.selectedBondId';

export interface Workspace {
  samples: SamplesResponse | null;
  samplesLoading: boolean;
  samplesError: unknown;
  reloadSamples: () => void;
  provenance: string | null;
  market: MarketSnapshot | null;
  /** Valuation context actually sent to the backend. */
  context: ValuationContext | null;
  setContext: (context: ValuationContext) => void;
  selectedBondId: string | null;
  setSelectedBondId: (id: string) => void;
  selectedBond: Bond | null;
  bonds: Bond[];
}

const WorkspaceContext = createContext<Workspace | null>(null);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [samples, setSamples] = useState<SamplesResponse | null>(null);
  const [samplesLoading, setSamplesLoading] = useState(true);
  const [samplesError, setSamplesError] = useState<unknown>(null);
  const [nonce, setNonce] = useState(0);
  const [context, setContextState] = useState<ValuationContext | null>(null);
  const [selectedBondId, setSelectedBondIdState] = useState<string | null>(() => {
    try {
      return window.sessionStorage.getItem(SELECTED_KEY);
    } catch {
      return null;
    }
  });

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setSamplesLoading(true);
    getSamples({ signal: controller.signal })
      .then((s) => {
        if (!active) return;
        setSamples(s);
        setSamplesError(null);
        // Baseline valuation context from the sample bundle; user edits override.
        setContextState((current) => current ?? structuredClone(s.context));
        setSamplesLoading(false);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setSamplesError(err);
        setSamplesLoading(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [nonce]);

  const reloadSamples = useCallback(() => setNonce((n) => n + 1), []);
  const setContext = useCallback((c: ValuationContext) => setContextState(c), []);
  const setSelectedBondId = useCallback((id: string) => {
    setSelectedBondIdState(id);
    try {
      window.sessionStorage.setItem(SELECTED_KEY, id);
    } catch {
      /* session storage unavailable; in-memory selection still works */
    }
  }, []);

  const bonds = useMemo(() => samples?.bonds ?? [], [samples]);
  const selectedBond = useMemo(() => {
    if (bonds.length === 0) return null;
    const found = bonds.find((b) => b.bond_id === selectedBondId);
    return found ?? bonds[0] ?? null;
  }, [bonds, selectedBondId]);

  const value = useMemo<Workspace>(
    () => ({
      samples,
      samplesLoading,
      samplesError,
      reloadSamples,
      provenance: samples?.provenance ?? null,
      market: samples?.market ?? null,
      context,
      setContext,
      selectedBondId: selectedBond?.bond_id ?? selectedBondId,
      setSelectedBondId,
      selectedBond,
      bonds,
    }),
    [samples, samplesLoading, samplesError, reloadSamples, context, setContext, selectedBondId, setSelectedBondId, selectedBond, bonds],
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace(): Workspace {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error('useWorkspace must be used inside WorkspaceProvider');
  return ctx;
}
