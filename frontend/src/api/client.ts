import { parseExecutionReport } from './execution';
import { ApiError, apiErrorFromBody } from './errors';
import type {
  AnalyticsRequestPayload,
  AnalyticsResponse,
  BatchRequestPayload,
  BatchResponse,
  BenchmarkEvidence,
  CapabilitiesResponse,
  CashFlowsRequest,
  CashFlowsResponse,
  DemandArcRequest,
  DemandEvaluateRequest,
  DemandEvaluationResponse,
  DemandFitRequest,
  DemandFitResponse,
  DemandPortfolioRequest,
  DemandPortfolioResponse,
  ArcElasticity,
  HealthResponse,
  PriceRequestPayload,
  PriceResponse,
  SampleBondsResponse,
  SamplesResponse,
  ValidationEvidence,
  ValidateRequest,
  ValidateResponse,
  MarketSnapshot,
  ValuationContext,
} from './types';

/**
 * Relative API base. In development the Vite dev server proxies /api -> :8000.
 * In production the static bundle is served same-origin and the reverse proxy
 * forwards /api. Nothing here hardcodes a host.
 */
export const API_PREFIX = '/api/v1';

/** Serialize request bodies without ever converting decimal strings to number. */
function serializeBody(body: unknown): string {
  // JSON.stringify keeps strings exactly; we never Number() authoritative values.
  return JSON.stringify(body, (_key, value) => value);
}

export interface RequestOptions {
  signal?: AbortSignal;
}

async function request<T>(path: string, init: RequestInit = {}, options: RequestOptions = {}): Promise<T> {
  const url = `${API_PREFIX}${path}`;
  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      signal: options.signal ?? init.signal ?? null,
      headers: {
        Accept: 'application/json',
        ...(init.body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(init.headers ?? {}),
      },
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiError({
        kind: 'abort',
        status: 0,
        errorCode: 'ABORTED',
        message: 'Request was cancelled.',
      });
    }
    throw new ApiError({
      kind: 'network',
      status: 0,
      errorCode: 'NETWORK_ERROR',
      message:
        err instanceof Error
          ? `Network request failed: ${err.message}. Is the backend running at port 8000?`
          : 'Network request failed. Is the backend running at port 8000?',
      raw: err,
    });
  }

  const text = await response.text();
  let parsed: unknown = null;
  if (text.length > 0) {
    try {
      // JSON.parse of authoritative decimal strings is safe: they stay strings.
      parsed = JSON.parse(text);
    } catch {
      if (response.ok) {
        throw new ApiError({
          kind: 'parse',
          status: response.status,
          errorCode: 'PARSE_ERROR',
          message: 'Server returned a non-JSON response.',
          raw: text,
        });
      }
    }
  }

  if (!response.ok) {
    throw apiErrorFromBody(response.status, parsed ?? text);
  }
  return parsed as T;
}

export const getExecutionReport = (o?: RequestOptions) =>
  request<unknown>('/demo/execution', {}, o).then(parseExecutionReport);

// --------------------------------------------------------------- system
export const getHealth = (o?: RequestOptions) => request<HealthResponse>('/health', {}, o);
export const getCapabilities = (o?: RequestOptions) => request<CapabilitiesResponse>('/capabilities', {}, o);
export const getBenchmarks = (o?: RequestOptions) => request<BenchmarkEvidence>('/benchmarks', {}, o);
export const getValidation = (o?: RequestOptions) => request<ValidationEvidence>('/validation', {}, o);

// --------------------------------------------------------------- samples
export const getSamples = (o?: RequestOptions) => request<SamplesResponse>('/samples', {}, o);
export const getSampleBonds = (o?: RequestOptions) => request<SampleBondsResponse>('/samples/bonds', {}, o);
export const getSampleMarket = (o?: RequestOptions) => request<MarketSnapshot>('/samples/market', {}, o);
export const getSampleContext = (o?: RequestOptions) => request<ValuationContext>('/samples/context', {}, o);

// --------------------------------------------------------------- validate
export const validateInputs = (payload: ValidateRequest, o?: RequestOptions) =>
  request<ValidateResponse>('/validate', { method: 'POST', body: serializeBody(payload) }, o);

// --------------------------------------------------------------- pricing
export const postCashflows = (payload: CashFlowsRequest, o?: RequestOptions) =>
  request<CashFlowsResponse>('/cashflows', { method: 'POST', body: serializeBody(payload) }, o);

export const postPrice = (payload: PriceRequestPayload, o?: RequestOptions) =>
  request<PriceResponse>('/price', { method: 'POST', body: serializeBody(payload) }, o);

export const postBatch = (payload: BatchRequestPayload, o?: RequestOptions) =>
  request<BatchResponse>('/batch', { method: 'POST', body: serializeBody(payload) }, o);

// --------------------------------------------------------------- analytics
export const postAnalytics = (payload: AnalyticsRequestPayload, o?: RequestOptions) =>
  request<AnalyticsResponse>('/analytics', { method: 'POST', body: serializeBody(payload) }, o);

export const postScenarios = (payload: AnalyticsRequestPayload, o?: RequestOptions) =>
  request<AnalyticsResponse>('/scenarios', { method: 'POST', body: serializeBody(payload) }, o);

// --------------------------------------------------------------- demand
export const postDemandEvaluate = (payload: DemandEvaluateRequest, o?: RequestOptions) =>
  request<DemandEvaluationResponse>('/demand/evaluate', { method: 'POST', body: serializeBody(payload) }, o);

export const postDemandArc = (payload: DemandArcRequest, o?: RequestOptions) =>
  request<ArcElasticity>('/demand/arc', { method: 'POST', body: serializeBody(payload) }, o);

export const postDemandFit = (payload: DemandFitRequest, o?: RequestOptions) =>
  request<DemandFitResponse>('/demand/fit', { method: 'POST', body: serializeBody(payload) }, o);

export const postDemandPortfolio = (payload: DemandPortfolioRequest, o?: RequestOptions) =>
  request<DemandPortfolioResponse>('/demand/portfolio', { method: 'POST', body: serializeBody(payload) }, o);

// --------------------------------------------------------------- sizing
/** Maximum JSON body the backend accepts (10 MiB). */
export const MAX_REQUEST_BODY_BYTES = 10 * 1024 * 1024;
/** Maximum synchronous portfolio size. */
export const MAX_PORTFOLIO_BONDS = 5000;
/** Four concurrent calculation slots per worker. */
export const MAX_CONCURRENT_CPU_JOBS = 4;

/** Estimate UTF-8 body size in bytes without sending anything. */
export function estimateBodyBytes(payload: unknown): number {
  try {
    const json = serializeBody(payload);
    return new TextEncoder().encode(json).length;
  } catch {
    return Number.POSITIVE_INFINITY;
  }
}
