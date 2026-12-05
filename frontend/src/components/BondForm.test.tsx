import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { BondForm, convertBondType } from './BondForm';
import type { Bond, FixedRateBond } from '../api/types';

const fixed: FixedRateBond = {
  bond_id: 'B1', bond_type: 'FIXED_RATE', currency: 'USD', face_value: '1000.00',
  issue_date: '2024-06-15', maturity_date: '2029-06-15', redemption_factor: '1',
  day_count: 'ACT/ACT ISDA', business_day: 'MODIFIED_FOLLOWING', calendar_id: 'SYNTH_USD',
  settlement_lag: 2, end_of_month: false, stub_convention: 'NONE', coupon_rate: '0.0525', coupon_frequency: 'ANNUAL',
};

describe('convertBondType', () => {
  it('preserves common fields switching to ZERO_COUPON', () => {
    const z = convertBondType(fixed, 'ZERO_COUPON');
    expect(z.bond_type).toBe('ZERO_COUPON');
    expect(z.face_value).toBe('1000.00');
    expect(z.currency).toBe('USD');
    expect((z as { coupon_rate?: string }).coupon_rate).toBeUndefined();
    expect((z as { coupon_frequency?: string }).coupon_frequency).toBe('ZERO');
  });

  it('supplies FRN defaults switching to FLOATING_RATE', () => {
    const f = convertBondType(fixed, 'FLOATING_RATE');
    expect(f.bond_type).toBe('FLOATING_RATE');
    if (f.bond_type === 'FLOATING_RATE') {
      expect(f.reference_index).toBe('SYNTH_SOFR_3M');
      expect(f.reset_frequency).toBe('ZERO');
      expect(f.fixing_lag).toBe(2);
      expect(typeof f.spread).toBe('string');
    }
  });
});

describe('BondForm conditional fields', () => {
  it('shows coupon fields for FIXED_RATE, hides FRN fields', () => {
    render(<BondForm stubOptions={["NONE"]} stubPending={false} bond={fixed} onChange={() => undefined} />);
    expect(screen.getByLabelText(/Coupon rate/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Reference index/i)).not.toBeInTheDocument();
  });

  it('shows FRN fields for FLOATING_RATE', async () => {
    let current: Bond = fixed;
    render(<BondForm stubOptions={["NONE"]} stubPending={false} bond={fixed} onChange={(b) => { current = b; }} />);
    await userEvent.selectOptions(screen.getByLabelText(/Bond type/i), 'FLOATING_RATE');
    expect(current.bond_type).toBe('FLOATING_RATE');
  });

  it('shows only the compatible floating reset frequency and preserves the explicit placeholder', () => {
    const bond = convertBondType(fixed, 'FLOATING_RATE');
    render(<BondForm stubOptions={['NONE']} stubPending={false} bond={bond} onChange={() => undefined} />);
    const select = screen.getByLabelText(/Reset frequency/i) as HTMLSelectElement;
    expect([...select.options].map((option) => option.value)).toEqual(['', 'ANNUAL']);
    expect(select).toHaveValue('');
  });

  it('keeps face value as a string input', async () => {
    let current: Bond = fixed;
    render(<BondForm stubOptions={["NONE"]} stubPending={false} bond={fixed} onChange={(b) => { current = b; }} />);
    const input = screen.getByLabelText(/Face value/i);
    await userEvent.clear(input);
    await userEvent.type(input, '1000.005');
    expect(current.face_value).toBe('1000.005');
    expect(typeof current.face_value).toBe('string');
  });
});
