import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import { HelmetProvider } from 'react-helmet-async';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { OverviewPage } from './overview-page';

const api = vi.fn();
vi.mock('@/lib/api', () => ({
  api: (...a: unknown[]) => api(...a),
  ApiError: class extends Error {},
}));
vi.mock('@/auth/auth-context', () => ({
  useAuth: () => ({ can: () => false }),
}));
vi.mock('recharts', async (orig) => {
  const m = await orig<typeof import('recharts')>();
  return { ...m, ResponsiveContainer: ({ children }: never) => children };
});

const dash = (o: object = {}) => ({
  recent: { opportunities: [], referrals: [] },
  period: '90',
  since: null,
  can: { youth: true, referrals: true, employers: true },
  tiles: {
    registered: 4,
    placed: 1,
    placement_rate: 25,
    referred: 2,
    submitted: 2,
    conversion: 50,
    active_employers: 1,
    open_opportunities: 1,
    open_for_opportunities: 3,
    median_days_to_placement: null,
    follow_ups: { due: 3, overdue: 1 },
  },
  project: '',
  projects: [
    { id: 'a', name: 'Project One' },
    { id: 'b', name: 'Project Two' },
  ],
  funnel: [],
  gender: [],
  age: [],
  pipeline: [],
  trend: [],
  counties: [],
  alerts: [],
  not_captured: [],
  metrics: [
    { name: 'Placed', meaning: 'Counted once.', approved: false },
    { name: 'Follow-ups due', meaning: 'Open check-ins.', approved: false },
  ],
  ...o,
});

const show = () =>
  render(
    <HelmetProvider>
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <OverviewPage />
        </MemoryRouter>
      </QueryClientProvider>
    </HelmetProvider>,
  );

describe('OverviewPage (NEW-063)', () => {
  beforeEach(() => {
    api.mockReset();
    api.mockImplementation((url: string) =>
      Promise.resolve(
        url.startsWith('/health') ? { status: 'ok', version: '1' } : dash(),
      ),
    );
  });

  it('shows the follow-ups tile with its working definition and overdue count', async () => {
    show();
    expect(await screen.findByText('Follow-ups due')).toBeTruthy();
    expect(screen.getByText('1 overdue')).toBeTruthy();
    expect(screen.getByText('Open check-ins.')).toBeTruthy();
    expect(screen.getAllByText(/Working definition/).length).toBeGreaterThan(1);
  });

  it('leaves the follow-ups tile out when the API withholds it', async () => {
    api.mockImplementation((url: string) =>
      Promise.resolve(
        url.startsWith('/health')
          ? { status: 'ok', version: '1' }
          : dash({ tiles: { ...dash().tiles, follow_ups: null } }),
      ),
    );
    show();
    await screen.findByText('Registered youth');
    expect(screen.queryByText('Follow-ups due')).toBeNull();
  });

  it('asks the API for the chosen project and offers the visible ones', async () => {
    show();
    await screen.findByText('Registered youth');
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        expect.stringContaining('/reporting/dashboard?period=90&project='),
      ),
    );
    expect(screen.getByLabelText('All projects')).toBeTruthy();
  });
});
