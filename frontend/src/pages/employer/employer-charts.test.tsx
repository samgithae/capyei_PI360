import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import { HelmetProvider } from 'react-helmet-async';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { EmployerCharts } from './employer-charts';
import { EmployerDashboardPage } from './employer-dashboard';
import type { Charts } from './employer-types';

const api = vi.fn();
vi.mock('@/lib/api', () => ({
  api: (...a: unknown[]) => api(...a),
  ApiError: class extends Error {},
}));
vi.mock('recharts', async (orig) => {
  const m = await orig<typeof import('recharts')>();
  return { ...m, ResponsiveContainer: ({ children }: never) => children };
});

const charts = (o: Partial<Charts> = {}): Charts => ({
  trend: [
    { month: '2026-11', label: 'Nov 2026', referred: 4, placed: 1 },
    { month: '2026-12', label: 'Dec 2026', referred: 6, placed: 2 },
  ],
  hires_total: 6,
  people_placed: {
    total: 6,
    shown: true,
    min_people: 5,
    small_group: 3,
    groups: [
      { key: 'female', label: 'Female', count: 4 },
      { key: 'small_groups', label: 'Smaller groups combined', count: 2 },
    ],
  },
  funnel: [
    { key: 'referred', label: 'Referred', count: 10 },
    { key: 'reviewed', label: 'Looked at', count: 7 },
    { key: 'interviewed', label: 'Interviewed', count: 4 },
    { key: 'selected', label: 'Selected', count: 3 },
    { key: 'placed', label: 'Placed', count: 3 },
  ],
  by_opportunity: [
    { opportunity_id: 'o1', opportunity: 'Clerk', referred: 6, placed: 2 },
    { opportunity_id: 'o2', opportunity: 'Driver', referred: 4, placed: 1 },
  ],
  more_opportunities: 0,
  decision: {
    buckets: [
      { key: '0-1', label: '0 to 1 day', count: 2 },
      { key: '2-3', label: '2 to 3 days', count: 1 },
    ],
    decided: 3,
    undecided: 2,
    median_days: 1,
    min_for_median: 3,
  },
  ...o,
});

const show = (c: Charts) =>
  render(
    <MemoryRouter>
      <EmployerCharts charts={c} />
    </MemoryRouter>,
  );

describe('EmployerCharts', () => {
  it('gives every chart its numbers in a table for screen readers', () => {
    show(charts());
    const month = screen.getByRole('table', {
      name: 'Referred and placed, by month',
    });
    const dec = within(month).getByRole('row', { name: /Dec 2026/ });
    expect(dec).toHaveTextContent('6');
    expect(dec).toHaveTextContent('2');
    expect(
      within(
        screen.getByRole('table', { name: 'How far referrals get' }),
      ).getByRole('row', { name: /Looked at/ }),
    ).toHaveTextContent('7');
    expect(
      screen.getByRole('table', {
        name: 'Referred and placed, by opportunity',
      }),
    ).toHaveTextContent('Clerk');
    expect(
      screen.getByRole('table', { name: 'Time from referral to decision' }),
    ).toHaveTextContent('0 to 1 day');
  });

  it('lists the people placed by gender with small groups combined', () => {
    show(charts());
    const list = screen.getByRole('list', { name: 'People placed with you' });
    expect(list).toHaveTextContent('Female');
    expect(list).toHaveTextContent('4 (67%)');
    expect(list).toHaveTextContent('Smaller groups combined');
    expect(
      screen.getByText('Groups of fewer than 3 people are combined.'),
    ).toBeInTheDocument();
  });

  it('hides the gender split until enough people have been placed', () => {
    show(
      charts({
        hires_total: 2,
        people_placed: {
          total: 2,
          shown: false,
          min_people: 5,
          small_group: 3,
          groups: [],
        },
      }),
    );
    expect(
      screen.queryByRole('list', { name: 'People placed with you' }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByText(/shown once at least 5 people have been/),
    ).toBeInTheDocument();
  });

  it('gives a typical decision time only when there are enough decisions', () => {
    show(charts());
    expect(
      screen.getByText('Typically 1 day, over 3 decided referrals.'),
    ).toBeInTheDocument();
    expect(
      screen.getByText('2 referrals are still waiting for a decision.'),
    ).toBeInTheDocument();
  });

  it('says why there is no typical time with too few decisions', () => {
    show(
      charts({
        decision: {
          buckets: [],
          decided: 2,
          undecided: 0,
          median_days: null,
          min_for_median: 3,
        },
      }),
    );
    expect(
      screen.getByText('2 referrals decided. A typical time is shown from 3.'),
    ).toBeInTheDocument();
  });

  it('draws no decision chart before the first decision', () => {
    show(
      charts({
        decision: {
          buckets: [{ key: '0-1', label: '0 to 1 day', count: 0 }],
          decided: 0,
          undecided: 2,
          median_days: null,
          min_for_median: 3,
        },
      }),
    );
    expect(
      screen.getByText('No referral has been decided yet.'),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('table', { name: 'Time from referral to decision' }),
    ).not.toBeInTheDocument();
  });

  it('says how many opportunities are left out', () => {
    show(charts({ more_opportunities: 3 }));
    expect(
      screen.getByText('Your 2 busiest opportunities. 3 others not shown.'),
    ).toBeInTheDocument();
  });

  it('shows nothing before the first referral or hire', () => {
    const { container } = show(
      charts({
        hires_total: 0,
        funnel: [{ key: 'referred', label: 'Referred', count: 0 }],
      }),
    );
    expect(container).toBeEmptyDOMElement();
  });
});

describe('EmployerDashboardPage charts', () => {
  beforeEach(() => api.mockReset());

  const page = (body: object, analytics: object = {}) => {
    api.mockImplementation((path: string) =>
      Promise.resolve(
        path === '/employer/me'
          ? { employer: { name: 'Acme' }, member: { name: 'Ann' } }
          : path === '/employer/analytics'
            ? analytics
            : body,
      ),
    );
    return render(
      <HelmetProvider>
        <QueryClientProvider client={new QueryClient()}>
          <MemoryRouter>
            <EmployerDashboardPage />
          </MemoryRouter>
        </QueryClientProvider>
      </HelmetProvider>,
    );
  };
  const base = {
    can: { opportunities: false, referrals: true, team: false },
    attention: [],
    activity: [],
  };

  it('loads the charts in their own request', async () => {
    page(base, { can: { referrals: true }, ...charts() });
    expect(
      await screen.findByRole('heading', { name: 'Your hiring at a glance' }),
    ).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith('/employer/analytics');
  });

  it('shows no charts to a role that may not open referrals', async () => {
    page({ ...base, can: { ...base.can, referrals: false } });
    expect(await screen.findByText('Recent activity')).toBeInTheDocument();
    expect(api).not.toHaveBeenCalledWith('/employer/analytics');
    expect(
      screen.queryByRole('heading', { name: 'Your hiring at a glance' }),
    ).not.toBeInTheDocument();
  });
});
