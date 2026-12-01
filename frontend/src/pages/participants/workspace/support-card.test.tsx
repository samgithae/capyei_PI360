import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { SupportCard, type Support } from './support-card';

const api = vi.fn();
vi.mock('@/lib/api', () => ({
  api: (...a: unknown[]) => api(...a),
  ApiError: class extends Error {},
}));
let perms = new Set<string>();
vi.mock('@/auth/auth-context', () => ({
  useAuth: () => ({ can: (p: string) => perms.has(p) }),
}));

const base: Support = {
  flags: [],
  last_review: null,
  paused_until: null,
  numbers: {},
  outcomes: { contacted: 'Contacted the youth', no_action: 'No action needed' },
  not_captured: ['Missing documents'],
};

function show(body: Support) {
  api.mockReset().mockResolvedValue(body);
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <SupportCard participantId="p1" />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe('SupportCard', () => {
  beforeEach(() => {
    perms = new Set(['participants.view_profile', 'referrals.edit']);
  });

  it('says plainly when no flag applies, with no review button', async () => {
    show(base);
    expect(await screen.findByText(/No support flags/)).toBeTruthy();
    expect(screen.queryByText('Mark reviewed')).toBeNull();
    expect(api).toHaveBeenCalledWith('/participants/p1/support');
  });

  it('shows each flag with its fact and the last review beside it', async () => {
    show({
      ...base,
      flags: [
        {
          code: 'unsuccessful',
          label: 'Several unsuccessful referrals',
          detail: '3 unsuccessful referrals in the last 90 days',
          days: 0,
        },
      ],
      last_review: {
        outcome: 'contacted',
        outcome_label: 'Contacted the youth',
        note: 'Called on Monday',
        by: 'Amina',
        at: '2026-11-28T09:00:00Z',
      },
      paused_until: '2026-12-12T09:00:00Z',
    });
    expect(
      await screen.findByText('3 unsuccessful referrals in the last 90 days'),
    ).toBeTruthy();
    expect(
      screen.getByText(/Contacted the youth, 2026-11-28 by Amina/),
    ).toBeTruthy();
    expect(screen.getByText(/until 2026-12-12/)).toBeTruthy();
  });

  it('records a review with the flags it answers', async () => {
    show({
      ...base,
      flags: [
        {
          code: 'stalled',
          label: 'Referral not moving',
          detail: 'x',
          days: 70,
        },
      ],
    });
    fireEvent.click(await screen.findByText('Mark reviewed'));
    fireEvent.click(await screen.findByText('Record review'));
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith('/participants/p1/support-review', {
        method: 'POST',
        body: JSON.stringify({
          outcome: 'contacted',
          note: '',
          flags: ['stalled'],
        }),
      }),
    );
  });

  it('hides the review button from people who cannot edit referrals', async () => {
    perms = new Set(['participants.view_profile']);
    show({
      ...base,
      flags: [
        {
          code: 'stalled',
          label: 'Referral not moving',
          detail: 'x',
          days: 70,
        },
      ],
    });
    expect(await screen.findByText('Referral not moving')).toBeTruthy();
    expect(screen.queryByText('Mark reviewed')).toBeNull();
  });
});
