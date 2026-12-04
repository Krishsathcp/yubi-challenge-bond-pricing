import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { estimateBodyBytes, postPrice } from './client';
import { ApiError, apiErrorFromBody, describeApiError, isApiError } from './errors';
import type { Bond } from './types';

const sampleBond: Bond = {
  bond_id: 'T', bond_type: 'FIXED_RATE', currency: 'USD', face_value: '1000.00',
  issue_date: '2024-06-15', maturity_date: '2029-06-15', redemption_factor: '1.0',
  day_count: 'ACT/ACT ISDA', business_day: 'MODIFIED_FOLLOWING', calendar_id: 'SYNTH_USD',
  settlement_lag: 2, end_of_month: false, stub_convention: 'NONE',
  coupon_rate: '0.0525', coupon_frequency: 'ANNUAL',
};

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

describe('API client', () => {
  beforeEach(() => { vi.restoreAllMocks(); });
  afterEach(() => { vi.restoreAllMocks(); });

  it('sends decimal strings unchanged; never converts to Number', async () => {
    let capturedBody = '';
    const fetchMock = vi.fn(async (_url: unknown, init?: RequestInit) => {
      capturedBody = String(init?.body ?? '');
      return jsonResponse(200, { pricing_implemented: true, execution_path: 'DECIMAL_REFERENCE', result: minimalPrice() });
    });
    vi.stubGlobal('fetch', fetchMock);

    const precise = { ...sampleBond, face_value: '100000000000000000000.12345678901234567890', coupon_rate: '0.052500000000000000001' };
    await postPrice({ bond: precise, annual_yield: '0.050000000000000000009' });

    expect(capturedBody).toContain('100000000000000000000.12345678901234567890');
    expect(capturedBody).toContain('0.052500000000000000001');
    expect(capturedBody).toContain('0.050000000000000000009');
    // It must not have been rounded/truncated to JS-number precision.
    expect(capturedBody).not.toContain('100000000000000000000.12,');
    expect(capturedBody).not.toContain('1e+20');
  });

  it('posts to relative /api/v1 paths', async () => {
    const fetchMock = vi.fn(async (_url: unknown, _init?: RequestInit) => jsonResponse(200, { pricing_implemented: true, execution_path: 'X', result: minimalPrice() }));
    vi.stubGlobal('fetch', fetchMock);
    await postPrice({ bond: sampleBond });
    const url = fetchMock.mock.calls[0]?.[0];
    expect(String(url)).toBe('/api/v1/price');
    const init = fetchMock.mock.calls[0]?.[1];
    expect(init?.method).toBe('POST');
    expect((init?.headers as Record<string, string>)['Content-Type']).toBe('application/json');
  });

  it('preserves Decimal strings in parsed responses (no Number round-trip)', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(200, { pricing_implemented: true, execution_path: 'DECIMAL_REFERENCE', result: { ...minimalPrice(), dirty_per_100: '102.2634499585692186744352625', accrued_per_100: '0E+4' } })));
    const res = await postPrice({ bond: sampleBond });
    expect(res.result.dirty_per_100).toBe('102.2634499585692186744352625');
    expect(res.result.accrued_per_100).toBe('0E+4');
  });

  it('throws structured ApiError for ApiErrorResponse (422)', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(422, {
      error_code: 'VALIDATION_ERROR', message: 'Value must be strictly positive (got -1).',
      field: 'bond.ZERO_COUPON.face_value', bond_id: null, position: null, context: { error_count: 1 },
    })));
    const err = await postPrice({ bond: sampleBond }).catch((e: unknown) => e);
    expect(isApiError(err)).toBe(true);
    const api = err as ApiError;
    expect(api.status).toBe(422);
    expect(api.errorCode).toBe('VALIDATION_ERROR');
    expect(api.field).toBe('bond.ZERO_COUPON.face_value');
    expect(api.message).toContain('strictly positive');
    expect(api.context.error_count).toBe(1);
  });

  it('handles FastAPI {detail} protocol errors', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(422, { detail: [{ loc: ['body', 'bond'], msg: 'field required', type: 'missing' }] })));
    const err = await postPrice({ bond: sampleBond }).catch((e: unknown) => e);
    expect(isApiError(err)).toBe(true);
    expect((err as ApiError).message).toContain('body.bond');
  });

  it('handles HTTP 429 saturation', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse(429, { error_code: 'RATE_LIMITED', message: 'Calculation slots saturated.' })));
    const err = await postPrice({ bond: sampleBond }).catch((e: unknown) => e);
    expect((err as ApiError).status).toBe(429);
  });

  it('wraps network failure as NETWORK_ERROR', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('fetch failed'); }));
    const err = await postPrice({ bond: sampleBond }).catch((e: unknown) => e);
    expect(isApiError(err)).toBe(true);
    expect((err as ApiError).kind).toBe('network');
    expect((err as ApiError).errorCode).toBe('NETWORK_ERROR');
  });

  it('wraps aborts as ABORTED', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new DOMException('aborted', 'AbortError'); }));
    const err = await postPrice({ bond: sampleBond }).catch((e: unknown) => e);
    expect((err as ApiError).kind).toBe('abort');
    expect((err as ApiError).isAborted).toBe(true);
  });

  it('handles non-JSON error bodies', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('Internal Server Error', { status: 500 })));
    const err = await postPrice({ bond: sampleBond }).catch((e: unknown) => e);
    expect(isApiError(err)).toBe(true);
    expect((err as ApiError).status).toBe(500);
  });

  it('estimates body size in bytes', () => {
    expect(estimateBodyBytes({ a: 'x' })).toBeGreaterThan(0);
    expect(estimateBodyBytes({ s: '€' })).toBeGreaterThan(JSON.stringify({ s: '€' }).length);
  });
});

describe('error helpers', () => {
  it('apiErrorFromBody maps fields', () => {
    const e = apiErrorFromBody(400, { error_code: 'X', message: 'm', field: 'f', bond_id: 'b', position: 3, context: { a: 1 } });
    expect(e.field).toBe('f'); expect(e.bondId).toBe('b'); expect(e.position).toBe(3);
    expect(describeApiError(e)).toContain('field: f');
  });
});

function minimalPrice() {
  return {
    bond_id: 'T', bond_type: 'FIXED_RATE', currency: 'USD', valuation_date: '2026-06-15', settlement_date: '2026-06-17',
    snapshot_id: 'S', method: 'MARKET_CURVE', status: 'ACTIVE', discount_curve_id: 'C', face_value: '1000.00',
    dirty_monetary_price: '100', clean_monetary_price: '100', accrued_interest: '0', dirty_per_100: '100', clean_per_100: '100',
    accrued_per_100: '0', eligible_cash_flow_count: 1, annual_yield: null, yield_day_count: null, yield_compounding: null,
    compounding_frequency: null, working_precision: 28,
  };
}
