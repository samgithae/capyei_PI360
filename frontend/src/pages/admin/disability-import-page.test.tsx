import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { HelmetProvider } from 'react-helmet-async';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { DisabilityImportPage } from './disability-import-page';

const { api } = vi.hoisted(() => ({ api: vi.fn() }));
vi.mock('@/lib/api', () => ({
  api: (...a: unknown[]) => api(...a),
  ApiError: class extends Error {},
}));
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

describe('DisabilityImportPage', () => {
  beforeEach(() => api.mockReset());

  it('checks first, and only then allows the approved copy', async () => {
    api.mockResolvedValueOnce({
      columns: [{ key: 'Special needs?', rows: 4, candidate: true }],
    });
    render(
      <HelmetProvider>
        <MemoryRouter>
          <QueryClientProvider client={new QueryClient()}>
            <DisabilityImportPage />
          </QueryClientProvider>
        </MemoryRouter>
      </HelmetProvider>,
    );
    fireEvent.click(await screen.findByRole('button', { name: 'Choose' }));
    const approve = screen.getByRole('button', {
      name: 'Approve and copy answers',
    }) as HTMLButtonElement;
    expect(approve.disabled).toBe(true);
    api.mockResolvedValueOnce({
      key: 'Special needs?',
      would_set: 2,
      unmatched: 1,
      already_recorded: 1,
      set: 0,
    });
    fireEvent.click(screen.getByRole('button', { name: /Check first/ }));
    await waitFor(() => expect(approve.disabled).toBe(false));
    expect(
      await screen.findByText('Would be set', { exact: false }),
    ).toBeTruthy();
  });
});
