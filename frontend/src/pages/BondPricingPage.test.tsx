import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { BrowserRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { BondPricingPage } from './BondPricingPage';
import { WorkspaceProvider } from '../hooks/WorkspaceContext';
import type { Bond, SamplesResponse } from '../api/types';

const fixed: Bond = {
  bond_id: 'SYNTH-USD-FIXED-ANNUAL-01', bond_type: 'FIXED_RATE', currency: 'USD', face_value: '1000.00',
  issue_date: '2024-06-15', maturity_date: '2029-06-15', redemption_factor: '1.0',
  day_count: 'ACT/ACT ISDA', business_day: 'MODIFIED_FOLLOWING', calendar_id: 'SYNTH_USD',
  settlement_lag: 2, end_of_month: false, stub_convention: 'NONE', coupon_rate: '0.0525', coupon_frequency: 'ANNUAL',
};

const samples: SamplesResponse = {
  provenance: 'synthetic-test',
  bonds: [fixed],
  market: {
    snapshot_id: 'SNAP', as_of_date: '2026-06-15', provenance: 'synthetic',
    discount_curves: [{
      curve_id: 'C', currency: 'USD', as_of_date: '2026-06-15', value_type: 'DISCOUNT_FACTOR',
      day_count: 'ACT/365F', compounding: 'CONTINUOUS', interpolation: 'LOG_LINEAR_DF', extrapolation: 'NONE',
      nodes: [{ node_date: '2026-06-15', value: '1' }, { node_date: '2029-06-15', value: '0.85' }],
    }],
    projection_curves: [], fixings: [],
  },
  context: { valuation_date: '2026-06-15', settlement_date: '2026-06-17', snapshot_id: 'SNAP', yield_compounding: 'PERIODIC', rounding_policy: { working_precision: 28, price_decimal_places: 6, rate_decimal_places: 8, amount_decimal_places: 4, rounding_mode: 'HALF_UP' }, price_quote_basis: 'PER_100' },
  demand_models: [],
  demand_observations: [],
};

const priceResult = {
  pricing_implemented: true, execution_path: 'DECIMAL_REFERENCE',
  result: {
    bond_id: 'SYNTH-USD-FIXED-ANNUAL-01', bond_type: 'FIXED_RATE', currency: 'USD', valuation_date: '2026-06-15', settlement_date: '2026-06-17',
    snapshot_id: 'SNAP', method: 'MARKET_CURVE', status: 'ACTIVE', discount_curve_id: 'C', face_value: '1000.00',
    dirty_monetary_price: '1022.634499585692186744352625', clean_monetary_price: '1022.346828352815474415585502',
    accrued_interest: '0.2876712328767123287671232876', dirty_per_100: '102.2634499585692186744352625',
    clean_per_100: '102.2346828352815474415585502', accrued_per_100: '0.02876712328767123287671232876',
    eligible_cash_flow_count: 4, present_values: [], accruals: [], annual_yield: null, yield_day_count: null, yield_compounding: null, compounding_frequency: null, working_precision: 28,
  },
};

describe('BondPricingPage workflow', () => {
  beforeEach(() => { vi.restoreAllMocks(); });
  afterEach(() => { vi.restoreAllMocks(); });

  it('loads samples, prices on backend, shows authoritative Decimal results', async () => {
    const calls: Array<{ url: string; body: string }> = [];
    vi.stubGlobal('fetch', vi.fn(async (url: unknown, init?: RequestInit) => {
      const u = String(url);
      if (u.includes('/samples')) return json(200, samples);
      if (u.includes('/health')) return json(200, { status: 'ok', package_name: 'p', version: '0', engine_phase: 'x', prototype_notice: '' });
      if (u.includes('/price')) { calls.push({ url: u, body: String(init?.body ?? '') }); return json(200, priceResult); }
      return json(200, {});
    }));

    render(<BrowserRouter><WorkspaceProvider><BondPricingPage /></WorkspaceProvider></BrowserRouter>);

    // Sample bond loaded into editable form.
    await waitFor(() => expect(screen.getByLabelText(/Bond identifier/i)).toHaveValue('SYNTH-USD-FIXED-ANNUAL-01'));

    await waitFor(() => expect(screen.getByRole('button', { name: /Price bond/i })).toBeEnabled());
    await userEvent.click(screen.getByRole('button', { name: /Price bond/i }));

    await waitFor(() => expect(screen.getByText('102.2346828352815474415585502')).toBeInTheDocument());
    // Reconciliation values are backend strings.
    expect(screen.getByText('102.2634499585692186744352625')).toBeInTheDocument();
    expect(screen.getByText('0.02876712328767123287671232876')).toBeInTheDocument();

    const priceCall = calls.find((c) => c.url.endsWith('/price'));
    expect(priceCall).toBeTruthy();
    const sent = JSON.parse(priceCall!.body);
    expect(sent.bond.coupon_rate).toBe('0.0525'); // string preserved
    expect(sent.bond.face_value).toBe('1000.00');
    expect(sent.include_details).toBe(true);
  });

  it('explicit-yield mode sends annual_yield string + conventions', async () => {
    const calls: Array<{ url: string; body: string }> = [];
    vi.stubGlobal('fetch', vi.fn(async (url: unknown, init?: RequestInit) => {
      const u = String(url);
      if (u.includes('/samples')) return json(200, samples);
      if (u.includes('/price')) { calls.push({ url: u, body: String(init?.body ?? '') }); return json(200, priceResult); }
      return json(200, {});
    }));

    render(<BrowserRouter><WorkspaceProvider><BondPricingPage /></WorkspaceProvider></BrowserRouter>);
    await waitFor(() => expect(screen.getByLabelText(/Bond identifier/i)).toHaveValue('SYNTH-USD-FIXED-ANNUAL-01'));

    await userEvent.selectOptions(screen.getByLabelText(/Method/i), 'EXPLICIT_YIELD');
    expect(screen.queryByRole('option', { name: 'ACT/ACT ICMA' })).toBeInTheDocument();
    const yieldBasis = screen.getByLabelText(/Yield day-count/i);
    expect(Array.from((yieldBasis as HTMLSelectElement).options, (option) => option.value)).not.toContain('ACT/ACT ICMA');
    const yieldInput = screen.getByLabelText(/Annual yield/i);
    await userEvent.clear(yieldInput);
    await userEvent.type(yieldInput, '0.050000000000000000001');
    await waitFor(() => expect(screen.getByRole('button', { name: /Price bond/i })).toBeEnabled());
    await userEvent.click(screen.getByRole('button', { name: /Price bond/i }));

    await waitFor(() => expect(calls.some((c) => c.url.endsWith('/price'))).toBe(true));
    const sent = JSON.parse(calls.find((c) => c.url.endsWith('/price'))!.body);
    expect(sent.annual_yield).toBe('0.050000000000000000001');
    expect(sent.yield_compounding).toBe('PERIODIC');
    expect(sent.compounding_frequency).toBe(2);
    expect(sent.yield_day_count).toBe('ACT/365F');
  });

  it('checks the contractual grid, removes incompatible stubs and requires a new choice after date edits', async () => {
    const calls: Array<{url: string; body: unknown}> = [];
    vi.stubGlobal('fetch', vi.fn(async (url: unknown, init?: RequestInit) => {
      const u = String(url);
      if (u.endsWith('/samples')) return json(200, samples);
      if (u.endsWith('/validate')) {
        const body = JSON.parse(String(init?.body));
        calls.push({ url: u, body });
        expect(body.check_schedules).toBe(true);
        const bond = body.bonds[0];
        if (bond.issue_date === '2024-06-15' && bond.stub_convention !== 'NONE') {
          return json(422, { error_code: 'INVALID_BOND_TERMS', message: 'Declared stub has no partial period on the contractual grid.' });
        }
        if (bond.issue_date === '2024-07-15' && bond.stub_convention === 'NONE') {
          return json(422, { error_code: 'INVALID_BOND_TERMS', message: 'Schedule has a partial period but declares NONE.' });
        }
      }
      if (u.endsWith('/price')) {
        calls.push({ url: u, body: JSON.parse(String(init?.body)) });
        return json(200, priceResult);
      }
      return json(200, {});
    }));
    render(<BrowserRouter><WorkspaceProvider><BondPricingPage /></WorkspaceProvider></BrowserRouter>);
    const stub = await screen.findByLabelText(/Stub convention/i);
    const price = screen.getByRole('button', { name: /Price bond/i });
    expect(price).toBeDisabled();
    await waitFor(() => expect(price).toBeEnabled());
    expect(stub).toHaveValue('NONE');
    expect(screen.queryByRole('option', {name:'LONG_FRONT'})).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Issue date/i), { target: { value: '2024-07-15' } });
    await waitFor(() => expect(stub).toBeEnabled());
    expect(stub).toHaveValue('');
    expect(price).toBeDisabled();
    await userEvent.click(price);
    expect(calls.some((call) => call.url.endsWith('/price'))).toBe(false);
    await userEvent.selectOptions(stub, 'LONG_FRONT');
    await userEvent.click(price);
    await waitFor(() => expect(calls.find((call) => call.url.endsWith('/price'))?.body)
      .toMatchObject({ bond: { stub_convention: 'LONG_FRONT' } }));
    await userEvent.click(screen.getByRole('button', {name:/Reset to sample/i}));
    await waitFor(() => expect(stub).toHaveValue('NONE'));
    await waitFor(() => expect(screen.queryByRole('option', {name:'LONG_FRONT'})).not.toBeInTheDocument());
  });

  it('surfaces structured backend errors', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: unknown) => {
      const u = String(url);
      if (u.includes('/samples')) return json(200, samples);
      if (u.includes('/price')) return json(422, { error_code: 'VALIDATION_ERROR', message: 'Value must be strictly positive.', field: 'bond.face_value', bond_id: 'X', position: null, context: {} });
      return json(200, {});
    }));
    render(<BrowserRouter><WorkspaceProvider><BondPricingPage /></WorkspaceProvider></BrowserRouter>);
    await waitFor(() => expect(screen.getByLabelText(/Bond identifier/i)).toHaveValue('SYNTH-USD-FIXED-ANNUAL-01'));
    await waitFor(() => expect(screen.getByRole('button', { name: /Price bond/i })).toBeEnabled());
    await userEvent.click(screen.getByRole('button', { name: /Price bond/i }));
    await waitFor(() => expect(screen.getByText(/Pricing failed/i)).toBeInTheDocument());
    expect(screen.getByText(/Value must be strictly positive/i)).toBeInTheDocument();
  });
});

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}
