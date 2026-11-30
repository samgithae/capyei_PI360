import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { VerificationTab } from './verification-tab';

const api = vi.fn();
const post = vi.fn();
vi.mock('@/lib/api', () => ({
  api: (...a: unknown[]) => api(...a),
  post: (...a: unknown[]) => post(...a),
  ApiError: class extends Error {},
}));
vi.mock('@/auth/auth-context', () => ({
  useAuth: () => ({ can: () => true }),
}));

// jsdom has no layout; the popover select needs these to open.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
Element.prototype.scrollIntoView ??= () => {};

const profile = {
  qualifications: [],
  skills: [
    { id: 's1', skill: 'Welding', proficiency: 2, source: 'youth' },
    { id: 's2', skill: 'Cooking', proficiency: 3, source: 'youth' },
  ],
  experience: [],
  certifications: [],
  practical: [],
  languages: [],
  options: {
    verification_methods: [{ id: 'interview', name: 'Interview' }],
    verification_statuses: [],
  },
};

function show() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <VerificationTab id="p1" />
    </QueryClientProvider>,
  );
}

describe('VerificationTab bulk check', () => {
  beforeEach(() => {
    api.mockReset().mockResolvedValue(profile);
    post.mockReset().mockResolvedValue({});
  });

  it('checks every selected entry with one method and note', async () => {
    show();
    fireEvent.click(await screen.findByLabelText('Select all entries'));
    expect(screen.getByText('2 entries selected')).toBeTruthy();
    fireEvent.click(screen.getByText('Choose a method'));
    fireEvent.click(await screen.findByText('Interview'));
    fireEvent.click(screen.getByText('Apply to 2 selected'));
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith('/participants/p1/verification/bulk', {
        items: [
          { kind: 'skill', id: 's1' },
          { kind: 'skill', id: 's2' },
        ],
        status: 'verified',
        method: 'interview',
        notes: '',
      }),
    );
  });

  it('cannot apply Verified until a method is chosen', async () => {
    show();
    fireEvent.click(await screen.findByLabelText('Select Welding'));
    const apply = screen.getByText('Apply to 1 selected') as HTMLButtonElement;
    expect(apply.disabled).toBe(true);
  });
});
