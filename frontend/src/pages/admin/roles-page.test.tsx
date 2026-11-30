import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { HelmetProvider } from 'react-helmet-async';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { RolesPage } from './roles-page';

const { api } = vi.hoisted(() => ({ api: vi.fn() }));
vi.mock('@/lib/api', () => ({
  api: (...a: unknown[]) => api(...a),
  ApiError: class extends Error {},
}));
vi.mock('sonner', () => ({ toast: { success: vi.fn() } }));

vi.stubGlobal(
  'ResizeObserver',
  class {
    observe() {}
    unobserve() {}
    disconnect() {}
  },
);

const role = {
  id: 7,
  name: 'Placement officer',
  description: '',
  permissions: ['youth.view'],
  active: true,
  is_system: true,
  user_count: 2,
};
const catalogue = [
  {
    code: 'youth.view',
    label: 'View youth',
    group: 'Youth',
    grant_only: false,
  },
  {
    code: 'participants.view_disability',
    label: 'View and record disability',
    group: 'Youth',
    grant_only: false,
  },
  {
    code: 'restricted.view_background',
    label: 'View household data',
    group: 'Restricted',
    grant_only: true,
  },
];

describe('RolesPage', () => {
  beforeEach(() => {
    api.mockReset();
    api.mockImplementation((path: string) =>
      Promise.resolve(path.endsWith('permissions') ? catalogue : [role]),
    );
  });

  it('lets an administrator tick View and record disability and save', async () => {
    render(
      <HelmetProvider>
        <MemoryRouter>
          <QueryClientProvider client={new QueryClient()}>
            <RolesPage />
          </QueryClientProvider>
        </MemoryRouter>
      </HelmetProvider>,
    );
    fireEvent.click(
      await screen.findByRole('button', { name: 'Edit permissions' }),
    );
    expect(screen.queryByLabelText('View household data')).toBeNull();
    fireEvent.click(await screen.findByLabelText('View and record disability'));
    fireEvent.click(screen.getByRole('button', { name: 'Save role' }));
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        '/identity/roles/7',
        expect.objectContaining({
          method: 'PATCH',
          body: JSON.stringify({
            permissions: ['youth.view', 'participants.view_disability'],
          }),
        }),
      ),
    );
  });
});
