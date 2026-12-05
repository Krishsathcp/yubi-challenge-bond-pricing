import { act, renderHook } from '@testing-library/react';
import { expect, it } from 'vitest';
import { useCalculation } from './useCalculation';

it('aborts a request when its inputs change and discards a late completion', async () => {
  const { result, rerender } = renderHook(({ key }) => useCalculation<string>(key), {
    initialProps: { key: 'first' },
  });
  let signal: AbortSignal | undefined;
  let resolve: (value: string) => void = () => {};
  let pending: Promise<void>;
  act(() => {
    pending = result.current.calculate((current) => new Promise<string>((done) => {
      signal = current;
      resolve = done;
    }));
  });
  expect(result.current.loading).toBe(true);
  rerender({ key: 'second' });
  expect(signal?.aborted).toBe(true);
  await act(async () => { resolve('stale'); await pending; });
  expect(result.current.result).toBeNull();
  await act(() => result.current.calculate(async () => 'current'));
  expect(result.current.result).toBe('current');
  rerender({ key: 'first' });
  expect(result.current.result).toBeNull();
});
