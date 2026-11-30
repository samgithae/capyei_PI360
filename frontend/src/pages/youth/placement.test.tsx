import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { HelmetProvider } from 'react-helmet-async';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { MyPlacementPage } from './my-placement';

const api = vi.fn();
const post = vi.fn();
vi.mock('@/lib/api', () => ({
  api: (...a: unknown[]) => api(...a),
  post: (...a: unknown[]) => post(...a),
  ApiError: class extends Error {},
}));

const row = (o: object) => ({
  id: 'p1',
  employer: 'Acme Traders',
  designation: 'Cashier',
  pathway: 'wage',
  start_date: '2026-03-01',
  end_date: null,
  running: true,
  exit_feedback: null,
  can_give_feedback: false,
  ...o,
});

const show = () =>
  render(
    <HelmetProvider>
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <MyPlacementPage />
        </MemoryRouter>
      </QueryClientProvider>
    </HelmetProvider>,
  );

describe('MyPlacementPage', () => {
  beforeEach(() => {
    api.mockReset();
    post.mockReset();
  });

  it('shows a running and an ended job, and the feedback form only for the ended one', async () => {
    api.mockResolvedValue({
      referrals: [],
      placements: [
        row({}),
        row({
          id: 'p0',
          running: false,
          end_date: '2026-06-01',
          can_give_feedback: true,
        }),
      ],
    });
    show();
    expect(await screen.findByText('Still working here')).toBeTruthy();
    expect(screen.getAllByText('How was this job for you?')).toHaveLength(1);
  });

  it('sends the rating and the comment', async () => {
    api.mockResolvedValue({
      referrals: [],
      placements: [
        row({
          running: false,
          end_date: '2026-06-01',
          can_give_feedback: true,
        }),
      ],
    });
    post.mockResolvedValue({});
    show();
    fireEvent.click(await screen.findByLabelText(/^2 –/));
    fireEvent.change(screen.getByLabelText(/Anything you want to tell us/), {
      target: { value: 'Late pay' },
    });
    fireEvent.click(screen.getByText('Send feedback'));
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith('/youth/placement/p1/exit-feedback', {
        rating: 2,
        comment: 'Late pay',
      }),
    );
  });

  it('asks for a rating before sending', async () => {
    api.mockResolvedValue({
      referrals: [],
      placements: [
        row({
          running: false,
          end_date: '2026-06-01',
          can_give_feedback: true,
        }),
      ],
    });
    show();
    fireEvent.click(await screen.findByText('Send feedback'));
    expect((await screen.findByRole('alert')).textContent).toMatch(/Choose/);
    expect(post).not.toHaveBeenCalled();
  });

  it('shows a given rating read-only and reports a job change', async () => {
    api.mockResolvedValue({
      referrals: [],
      placements: [
        row({
          running: false,
          end_date: '2026-06-01',
          exit_feedback: { rating: 4, comment: '', given_on: '2026-06-02' },
        }),
      ],
    });
    post.mockResolvedValue({ reported: true });
    show();
    expect(await screen.findByText(/Your feedback: 4 out of 5/)).toBeTruthy();
    expect(screen.queryByText('Send feedback')).toBeNull();
    fireEvent.change(screen.getByLabelText(/What changed/), {
      target: { value: 'Moved to Beta' },
    });
    fireEvent.click(screen.getByText('I changed jobs'));
    expect(await screen.findByRole('status')).toBeTruthy();
    expect(post).toHaveBeenCalledWith('/youth/job-change', {
      note: 'Moved to Beta',
    });
  });

  it('offers a rating for the running job after "I changed jobs"', async () => {
    api.mockResolvedValue({
      referrals: [],
      placements: [row({ can_rate_leaving: true })],
    });
    post.mockResolvedValue({ reported: true });
    show();
    await screen.findByText('I changed jobs');
    expect(screen.queryByText('How was this job for you?')).toBeNull();
    fireEvent.click(screen.getByText('I changed jobs'));
    expect(await screen.findByText('How was this job for you?')).toBeTruthy();
    expect(screen.getByText(/the job you left: Cashier at Acme/)).toBeTruthy();
  });
});
