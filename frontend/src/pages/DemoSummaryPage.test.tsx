import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { executionBudget, parseExecutionReport } from '../api/execution';
import { downloadCsv, downloadJson } from '../utils/download';
import { DemoSummaryPage } from './DemoSummaryPage';

vi.mock('../utils/download', () => ({ downloadCsv: vi.fn(), downloadJson: vi.fn() }));

beforeAll(() => {
  // jsdom lacks native modal methods. Edge tests cover focus and modal inertness.
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
});

const exact = '102.2346828352815474415585502';
const quotes = {
  clean_per_100: exact, dirty_per_100: '102.2634499585692186744352625',
  clean_monetary_price: '1022.346828352815474415585502',
  dirty_monetary_price: '1022.634499585692186744352625',
  accrued_interest: '0.2876712328767123287671232876',
  currency: 'USD', bond_id: 'TEST-01', eligible_cash_flow_count: 4,
};
const report = {
  schema_version: 1, execution_id: 'test-run-01', started_at_utc: '2026-12-04T12:40:06.233066+00:00',
  status: 'passed',
  timings_seconds: { total: 24.875, docker_build: 20.796, application_readiness: 3.172, sample_evaluation: 0.157 },
  time_limit: { seconds: 180, status: 'within_limit' },
  results: [{ bond_id: 'TEST-01', bond_type: 'FIXED_RATE', actual: quotes, expected: quotes, validation: 'passed', comparison: 'exact' }],
};
const evidence = { historical_phase9_counts: { total_tests_passed: 367, quantlib_reference_cases: 97, frozen_reference_fixtures: 19 } };
const benchmarks = { workloads: [{ family: 'Repeated', bonds: 100000, decimal_median_s: 66.496516, hybrid_median_s: 16.393762, speedup: 4.06 }] };

function setup(body: unknown, code = 200) {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const data = url.endsWith('/benchmarks') ? benchmarks : url.endsWith('/validation') ? evidence : body;
    return new Response(JSON.stringify(data), {
      status: url.endsWith('/demo/execution') ? code : 200,
      headers: { 'Content-Type': 'application/json' },
    });
  }));
  render(<MemoryRouter initialEntries={['/demo-summary']}><Routes>
    <Route path="/demo-summary" element={<DemoSummaryPage />} />
    <Route path="/" element={<h1>Dashboard route</h1>} />
  </Routes></MemoryRouter>);
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

describe('Demo Summary', () => {
  it('renders live data and separate historical evidence and preserves the exact downloads', async () => {
    setup(report);
    expect(screen.getByText('Loading execution report…')).toBeInTheDocument();
    await screen.findByText('Execution verified');
    expect(screen.getByText('test-run-01')).toBeInTheDocument();
    expect(screen.getByText('102.234683')).toBeInTheDocument();
    await userEvent.click(screen.getByText('Full-precision values'));
    expect(screen.getAllByText(exact)).toHaveLength(2);
    expect(screen.getByText('155.125 s remaining')).toBeInTheDocument();
    expect(screen.getByText('13.8% consumed')).toBeInTheDocument();
    const history = screen.getByRole('region', { name: 'Historical evidence' });
    expect(within(history).getByText('367')).toBeInTheDocument();
    expect(within(history).getByText('Repeated')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Download report JSON' }));
    expect(downloadJson).toHaveBeenCalledWith('execution-report.json', report);
    await userEvent.click(screen.getByRole('button', { name: 'Download results CSV' }));
    expect(downloadCsv).toHaveBeenCalledWith('financial-verification.csv', expect.stringContaining(`${exact},${exact},exact,passed`));
    expect(screen.getByRole('link', { name: 'View raw JSON' })).toHaveAttribute('href', '/api/v1/demo/execution');
  });

  it('offers dashboard navigation when the report is missing', async () => {
    setup({ error_code: 'HTTP_404', message: 'Missing' }, 404);
    await screen.findByText('No execution report available');
    expect(screen.getByText(/scripts\/run_evaluator.py/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('link', { name: 'Enter Dashboard' }));
    expect(screen.getByRole('heading', { name: 'Dashboard route' })).toBeInTheDocument();
  });

  it('dismisses through the close button', async () => {
    setup(report);
    await screen.findByText('Execution verified');
    expect(screen.getByRole('dialog')).toHaveAccessibleName('High-Precision Bond Pricing Engine');
    await userEvent.click(screen.getByRole('button', { name: 'Close execution summary' }));
    expect(screen.getByRole('heading', { name: 'Dashboard route' })).toBeInTheDocument();
  });

  it('does not show success for an unsupported schema or an API failure', async () => {
    setup({ schema_version: 2 });
    expect(await screen.findByText(/Unsupported execution report schema/)).toBeInTheDocument();
    expect(screen.queryByText('Execution verified')).not.toBeInTheDocument();
  });

  it('shows an unavailable state for a server error', async () => {
    setup({ error_code: 'ERROR', message: 'Service temporarily unavailable.' }, 503);
    expect(await screen.findByText('Service temporarily unavailable.')).toBeInTheDocument();
    expect(screen.queryByText('Execution verified')).not.toBeInTheDocument();
  });

  it('shows failure, exceeded budget, and missing optional phase durations', async () => {
    setup({ ...report, status: 'failed', timings_seconds: { total: 225 }, time_limit: { seconds: 180, status: 'exceeded' }, results: [] });
    await screen.findByText('Execution failed');
    expect(screen.getByText('Time budget exceeded')).toBeInTheDocument();
    expect(screen.getByText('125.0% consumed')).toBeInTheDocument();
    expect(screen.getByText('0.000 s remaining')).toBeInTheDocument();
    expect(screen.getAllByText('Unavailable')).toHaveLength(3);
  });

  it('rejects numeric prices and calculates budget without financial coercion', () => {
    const encoded = { ...report, results: [{ ...report.results[0], actual: { ...quotes, clean_per_100: 102.23 } }] };
    expect(() => parseExecutionReport(encoded)).toThrow('Invalid execution report data.');
    expect(executionBudget(parseExecutionReport(report)).remaining).toBeCloseTo(155.125);
  });
});
