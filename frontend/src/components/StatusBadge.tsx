import type { CSSProperties } from 'react';

const VARIANTS: Record<string, string> = {
  ACTIVE: 'ok', CONVERGED: 'ok', connected: 'ok', valid: 'ok', ok: 'ok', AVAILABLE: 'ok', NUMPY_FLOAT64: 'info',
  INACTIVE: 'warn', ITERATION_LIMIT: 'warn', NO_BRACKET: 'warn', NO_MODEL: 'warn', connecting: 'warn',
  DECIMAL_FALLBACK: 'warn', DECIMAL_REFERENCE: 'info', PROJECTED: 'info', OBSERVED: 'ok', synthetic: 'warn',
  assumed: 'warn', observed: 'ok', simulated: 'info',
  ERROR: 'error', offline: 'error', NUMERICAL_FAILURE: 'error', INVALID_TARGET: 'error', UNSUPPORTED_CASH_FLOWS: 'error',
};

export function StatusBadge({ status, style }: { status: string; style?: CSSProperties }) {
  const variant = VARIANTS[status] ?? 'neutral';
  return (
    <span className={`badge badge--${variant}`} style={style} title={status}>
      {status}
    </span>
  );
}
