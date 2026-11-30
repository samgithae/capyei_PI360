import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { HelmetProvider } from 'react-helmet-async';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { RuleSettingsPage } from './rule-settings-page';

const api = vi.fn(async (path: string) =>
  path === '/rules/settings' ? [] : { required: true, flagged: 2 },
);
vi.mock('@/lib/api', () => ({
  api: (...a: [string]) => api(...a),
  ApiError: class extends Error {},
}));
vi.mock('@/auth/auth-context', () => ({
  useAuth: () => ({ can: () => true }),
}));
vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

describe('RuleSettingsPage', () => {
  it('flags youth with an unverified e-mail', async () => {
    render(
      <HelmetProvider>
        <QueryClientProvider client={new QueryClient()}>
          <MemoryRouter>
            <RuleSettingsPage />
          </MemoryRouter>
        </QueryClientProvider>
      </HelmetProvider>,
    );
    fireEvent.click(
      await screen.findByText('Flag youth with unverified e-mail'),
    );
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        '/contact-verification/flag-unverified',
        expect.objectContaining({ method: 'POST' }),
      ),
    );
  });
});
