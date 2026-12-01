import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { YouthNotificationBell } from './youth-bell';

const api = vi.fn();
const post = vi.fn();
vi.mock('@/lib/api', () => ({
  api: (...a: unknown[]) => api(...a),
  post: (...a: unknown[]) => post(...a),
  ApiError: class extends Error {},
}));

const at = new Date().toISOString();
const feed = {
  unread: 2,
  items: [
    {
      kind: 'interview',
      text: 'You are invited to an interview for Welder at Acme.',
      at,
      link: '/me/opportunities/r1',
      referral_id: 'r1',
      new: true,
    },
    {
      kind: 'registration_confirmed',
      text: 'Your registration is confirmed.',
      at,
      link: '/me',
      new: true,
    },
  ],
};

const wrap = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <YouthNotificationBell />
      </MemoryRouter>
    </QueryClientProvider>,
  );

function openMenu() {
  const button = screen.getByRole('button', { name: /Updates/ });
  fireEvent.pointerDown(button, { button: 0, ctrlKey: false });
}

describe('YouthNotificationBell', () => {
  beforeEach(() => {
    api.mockReset();
    post.mockReset();
  });

  it('shows how many updates are new', async () => {
    api.mockResolvedValue(feed);
    wrap();
    expect((await screen.findByTestId('bell-count')).textContent).toBe('2');
    expect(api).toHaveBeenCalledWith('/youth/notices');
  });

  it('lists the updates and marks them read when opened', async () => {
    api.mockResolvedValue(feed);
    post.mockResolvedValue({
      unread: 0,
      items: feed.items.map((i) => ({ ...i, new: false })),
    });
    wrap();
    await screen.findByTestId('bell-count');
    openMenu();
    expect(
      await screen.findByText(
        'You are invited to an interview for Welder at Acme.',
      ),
    ).toBeTruthy();
    expect(screen.getByText('See all on my dashboard')).toBeTruthy();
    await waitFor(() => expect(post).toHaveBeenCalledWith('/youth/notices'));
    await waitFor(() => expect(screen.queryByTestId('bell-count')).toBeNull());
  });

  it('stays hidden until the youth has agreed to the notice', async () => {
    api.mockRejectedValue(new Error('consent'));
    const { container } = wrap();
    await waitFor(() => expect(api).toHaveBeenCalled());
    expect(container.querySelector('button')).toBeNull();
  });
});
