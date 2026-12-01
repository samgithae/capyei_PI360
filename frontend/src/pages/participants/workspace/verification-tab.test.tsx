import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react';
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

// The trainer assessment card on this tab reads its own endpoint; it has nothing to show here.
const route = (body: unknown) => (url: string) =>
  Promise.resolve(
    url.includes('assessment')
      ? { instrument: [], scale: [1, 5], draft: null, history: [] }
      : body,
  );

function show() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <VerificationTab id="p1" />
    </QueryClientProvider>,
  );
}

describe('VerificationTab bulk check', () => {
  beforeEach(() => {
    api.mockReset().mockImplementation(route(profile));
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

describe('VerificationTab filters and evidence requests', () => {
  const checked = {
    ...profile,
    skills: [
      {
        ...profile.skills[0],
        verified: true,
        verification: {
          status: 'verified',
          method: 'interview',
          notes: '',
          decided_by: 'amina',
          decided_at: '2026-11-20',
        },
      },
      profile.skills[1],
    ],
  };
  beforeEach(() => {
    api.mockReset().mockImplementation(route(checked));
    post.mockReset().mockResolvedValue({});
  });

  it('a count tile filters the list to that status and back', async () => {
    show();
    await screen.findByLabelText('Select Cooking');
    fireEvent.click(screen.getByRole('button', { name: /^1\s*Verified$/ }));
    expect(screen.queryByLabelText('Select Cooking')).toBeNull();
    expect(screen.getByLabelText('Select Welding')).toBeTruthy();
    fireEvent.click(screen.getByText('Show all'));
    expect(screen.getByLabelText('Select Cooking')).toBeTruthy();
  });

  it('an evidence request must say what is needed, then saves as pending', async () => {
    show();
    await screen.findByLabelText('Select Cooking');
    fireEvent.click(screen.getByRole('button', { name: /Request evidence/ }));
    const dialog = await screen.findByRole('dialog');
    const submit = within(dialog).getByRole('button', {
      name: 'Request evidence',
    });
    fireEvent.click(submit);
    expect(
      await within(dialog).findByText('Say what evidence is needed.'),
    ).toBeTruthy();
    expect(post).not.toHaveBeenCalled();
    fireEvent.change(within(dialog).getByLabelText(/What evidence is needed/), {
      target: { value: 'Certificate copy' },
    });
    fireEvent.click(submit);
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith('/participants/p1/verification', {
        kind: 'skill',
        id: 's2',
        status: 'pending',
        method: '',
        notes: 'Certificate copy',
      }),
    );
  });
});
