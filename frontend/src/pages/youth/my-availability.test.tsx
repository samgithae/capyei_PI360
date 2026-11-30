import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { MyAvailability } from './my-availability';

const { api } = vi.hoisted(() => ({ api: vi.fn() }));
vi.mock('@/lib/api', () => ({
  api: (...a: unknown[]) => api(...a),
  ApiError: class extends Error {},
}));

const base = {
  reason: '',
  set_at: null,
  stale: false,
  open_referrals: 0,
};

const show = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MyAvailability />
    </QueryClientProvider>,
  );

describe('MyAvailability', () => {
  beforeEach(() => api.mockReset());

  it('is off after placement and the youth turns it on with the toggle', async () => {
    api.mockResolvedValueOnce({ ...base, open: false, source: 'placement' });
    show();
    const toggle = await screen.findByRole('switch');
    expect(toggle.getAttribute('aria-checked')).toBe('false');
    expect(screen.getByText(/Switched off when you were placed/)).toBeTruthy();

    api.mockResolvedValueOnce({ ...base, open: true, source: 'youth' });
    fireEvent.click(toggle);
    await waitFor(() =>
      expect(api).toHaveBeenLastCalledWith(
        '/youth/availability',
        expect.objectContaining({ body: JSON.stringify({ open: true }) }),
      ),
    );
    await waitFor(() =>
      expect(screen.getByRole('switch').getAttribute('aria-checked')).toBe(
        'true',
      ),
    );
  });
});
