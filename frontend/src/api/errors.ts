import type { ApiErrorResponse } from './types';

/** Structured error raised for any non-2xx response or transport failure. */
export class ApiError extends Error {
  readonly kind: 'api' | 'network' | 'parse' | 'abort';
  readonly status: number;
  readonly errorCode: string;
  readonly field: string | null;
  readonly bondId: string | null;
  readonly position: number | null;
  readonly context: Record<string, unknown>;
  readonly raw: unknown;

  constructor(init: {
    kind: 'api' | 'network' | 'parse' | 'abort';
    status: number;
    errorCode: string;
    message: string;
    field?: string | null;
    bondId?: string | null;
    position?: number | null;
    context?: Record<string, unknown>;
    raw?: unknown;
  }) {
    super(init.message);
    this.name = 'ApiError';
    this.kind = init.kind;
    this.status = init.status;
    this.errorCode = init.errorCode;
    this.field = init.field ?? null;
    this.bondId = init.bondId ?? null;
    this.position = init.position ?? null;
    this.context = init.context ?? {};
    this.raw = init.raw;
  }

  /** True when the failure was a user cancellation, not a server problem. */
  get isAborted(): boolean {
    return this.kind === 'abort';
  }
}

export function isApiError(err: unknown): err is ApiError {
  return err instanceof ApiError;
}

/** Human-readable one-line summary for display. */
export function describeApiError(err: unknown): string {
  if (isApiError(err)) {
    const parts = [err.message];
    if (err.field) parts.push(`field: ${err.field}`);
    if (err.bondId) parts.push(`bond: ${err.bondId}`);
    if (err.position !== null && err.position !== undefined) parts.push(`position: ${err.position}`);
    return parts.join(' · ');
  }
  if (err instanceof Error) return err.message;
  return String(err);
}

/** Build an ApiError from a backend ApiErrorResponse body. */
export function apiErrorFromBody(status: number, body: unknown): ApiError {
  if (body && typeof body === 'object') {
    const b = body as Partial<ApiErrorResponse> & { detail?: unknown };
    // FastAPI protocol-level errors use {detail: ...}; the app uses ApiErrorResponse.
    if (typeof b.error_code === 'string' && typeof b.message === 'string') {
      return new ApiError({
        kind: 'api',
        status,
        errorCode: b.error_code,
        message: b.message,
        field: typeof b.field === 'string' ? b.field : null,
        bondId: typeof b.bond_id === 'string' ? b.bond_id : null,
        position: typeof b.position === 'number' ? b.position : null,
        context: (b.context ?? {}) as Record<string, unknown>,
        raw: body,
      });
    }
    if (b.detail !== undefined) {
      const message = formatDetail(b.detail);
      return new ApiError({
        kind: 'api',
        status,
        errorCode: status === 422 ? 'VALIDATION_ERROR' : 'API_ERROR',
        message,
        raw: body,
      });
    }
  }
  return new ApiError({
    kind: 'api',
    status,
    errorCode: 'API_ERROR',
    message: typeof body === 'string' && body.length > 0 ? body : `Request failed with status ${status}`,
    raw: body,
  });
}

function formatDetail(detail: unknown): string {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => {
        if (d && typeof d === 'object') {
          const loc = Array.isArray((d as { loc?: unknown[] }).loc)
            ? (d as { loc: unknown[] }).loc.join('.')
            : '';
          const msg = (d as { msg?: string }).msg ?? JSON.stringify(d);
          return loc ? `${loc}: ${msg}` : msg;
        }
        return String(d);
      })
      .join('; ');
  }
  return JSON.stringify(detail);
}
