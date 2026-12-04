import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getHealth } from '../api/client';
import { useBackendStatus } from './useBackendStatus';

vi.mock('../api/client', () => ({ getHealth: vi.fn() }));
const get = vi.mocked(getHealth);
const healthy = { status: 'ok', package_name: 'engine', version: '1', engine_phase: 'test', prototype_notice: '' };

describe('backend health recovery', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => {
    vi.restoreAllMocks();
    vi.clearAllMocks();
    vi.useRealTimers();
  });

  it('recovers automatically after successive temporary failures', async () => {
    get.mockRejectedValueOnce(new Error('network')).mockRejectedValueOnce(new Error('network')).mockResolvedValue(healthy);
    const { result, unmount } = renderHook(useBackendStatus);
    await act(async () => {});
    expect(result.current.state).toBe('offline');
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(get).toHaveBeenCalledTimes(2);
    await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
    expect(result.current.state).toBe('connected');
    unmount();
  });

  it('defers hidden-tab polling, resumes visibly and avoids overlapping refreshes', async () => {
    const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden');
    let complete: (value: typeof healthy) => void = () => {};
    get.mockImplementationOnce(() => new Promise(resolve => { complete = resolve; }));
    const { result, unmount } = renderHook(useBackendStatus);
    expect(get).not.toHaveBeenCalled();
    visibility.mockReturnValue('visible');
    act(() => document.dispatchEvent(new Event('visibilitychange')));
    act(() => { result.current.refresh(); result.current.refresh(); });
    expect(get).toHaveBeenCalledTimes(1);
    await act(async () => complete(healthy));
    expect(result.current.state).toBe('connected');
    visibility.mockReturnValue('hidden');
    act(() => document.dispatchEvent(new Event('visibilitychange')));
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
    expect(get).toHaveBeenCalledTimes(1);
    unmount();
  });
});
