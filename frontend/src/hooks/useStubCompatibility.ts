import { useEffect, useState } from 'react';
import { validateInputs } from '../api/client';
import { isApiError } from '../api/errors';
import type { Bond, StubConvention } from '../api/types';
import { bondFeedback } from '../utils/compatibility';

export const STUB_OPTIONS: readonly StubConvention[] = ['NONE', 'SHORT_FRONT', 'LONG_FRONT', 'SHORT_BACK', 'LONG_BACK'];

const stubRules = [
  'Schedule has a partial period but declares NONE.',
  'Declared stub has no partial period on the contractual grid.',
  'Long stub requires an adjacent full coupon period.',
  'Explicit first_coupon_date disagrees with the contractual grid.',
  'Explicit penultimate_coupon_date disagrees with the contractual grid.',
];

export function useStubCompatibility(bond: Bond | null): { options: readonly StubConvention[]; pending: boolean } {
  const candidate = bond ? { ...bond, stub_convention: 'NONE' as const } : null;
  const key = candidate && candidate.bond_type !== 'ZERO_COUPON' && !bondFeedback(candidate).length
    ? JSON.stringify(candidate)
    : null;
  const [checked, setChecked] = useState<{ key: string; options: StubConvention[] } | null>(null);

  useEffect(() => {
    if (!key) return;
    const controller = new AbortController();
    const input = JSON.parse(key) as Bond;
    const timer = setTimeout(async () => {
      const options: StubConvention[] = [];
      for (const stub of STUB_OPTIONS) {
        if (controller.signal.aborted) return;
        try {
          await validateInputs({ bonds: [{ ...input, stub_convention: stub }], check_schedules: true }, { signal: controller.signal });
          options.push(stub);
        } catch (error) {
          if (controller.signal.aborted) return;
          if (!isApiError(error) || error.errorCode !== 'INVALID_BOND_TERMS' || !stubRules.includes(error.message)) {
            options.push(stub);
          }
        }
      }
      if (!controller.signal.aborted) setChecked({ key, options });
    }, 200);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [key]);

  const pending = key !== null && checked?.key !== key;
  const options = bond?.bond_type === 'ZERO_COUPON'
    ? ['NONE'] as const
    : pending ? [] : checked?.key === key ? checked?.options ?? STUB_OPTIONS : STUB_OPTIONS;
  return { options, pending };
}
