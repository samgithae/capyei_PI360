import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import { HelmetProvider } from 'react-helmet-async';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ActivatePage } from './activate-page';
import { PortalPage } from './portal-page';

const api = vi.fn();
const post = vi.fn();
vi.mock('@/lib/api', () => ({
  api: (...a: unknown[]) => api(...a),
  post: (...a: unknown[]) => post(...a),
  ApiError: class extends Error {},
}));
vi.mock('@/pages/participants/cv/cv-profile', () => ({
  CvProfile: () => <div>profile editor</div>,
}));

const wrap = (ui: React.ReactNode) =>
  render(
    <HelmetProvider>
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>{ui}</MemoryRouter>
      </QueryClientProvider>
    </HelmetProvider>,
  );

describe('ActivatePage', () => {
  beforeEach(() => {
    post.mockReset();
    window.location.hash = '';
  });

  it('refuses a link with no token', () => {
    wrap(<ActivatePage />);
    expect(screen.getByRole('alert').textContent).toMatch(/not complete/);
  });

  it('checks the token then lets the youth set a password', async () => {
    window.location.hash = '#token=abc';
    post.mockResolvedValue(undefined);
    wrap(<ActivatePage />);
    const pw = await screen.findByLabelText('Choose a password');
    fireEvent.change(pw, { target: { value: 'a-long-password-1' } });
    fireEvent.change(screen.getByLabelText('Type it again'), {
      target: { value: 'a-long-password-1' },
    });
    fireEvent.click(screen.getByText('Set password'));
    expect(await screen.findByText(/password is set/)).toBeTruthy();
    expect(post).toHaveBeenCalledWith('/youth/activate', {
      token: 'abc',
      password: 'a-long-password-1',
    });
  });
});

const profile = {
  qualifications: [{ id: 'q1', verified: true }],
  skills: [
    { id: 's1', verified: true },
    { id: 's2', verified: false },
  ],
  experience: [],
  certifications: [],
  practical: [],
  languages: [],
};
const cv = {
  completeness: {
    percent: 70,
    missing: [
      { key: 'summary', label: 'Summary', hint: 'Two to four sentences.' },
    ],
    suggestions: [],
  },
};
const journey = {
  steps: [],
  counts: { referred: 2, interview: 1, selected: 0, placed: 0 },
  latest: null,
  items: [
    {
      id: 'r1',
      opportunity: 'Barista',
      employer: 'Java House',
      ended: false,
      interview: { at: '2999-01-05T09:00:00Z', place: 'Westlands', note: '' },
    },
  ],
};

function route(
  given: boolean,
  availability = { open: false, source: 'youth' },
) {
  api.mockImplementation((url: string) => {
    if (url === '/youth/me')
      return Promise.resolve({
        name: 'Amina',
        consent: { version: 'v1', text: 'Notice text', given },
        profile,
      });
    if (url.includes('journey')) return Promise.resolve(journey);
    if (url.includes('availability')) return Promise.resolve(availability);
    if (url.includes('cv')) return Promise.resolve(cv);
    return Promise.resolve({});
  });
}

const at = (path: string) =>
  render(
    <HelmetProvider>
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={[path]}>
          <PortalPage />
        </MemoryRouter>
      </QueryClientProvider>
    </HelmetProvider>,
  );

describe('PortalPage', () => {
  beforeEach(() => {
    api.mockReset();
  });

  it('shows the consent notice before any profile', async () => {
    route(false);
    at('/me/profile');
    expect(await screen.findByText('Notice text')).toBeTruthy();
    expect(screen.queryByText('profile editor')).toBeNull();
    expect(screen.queryByRole('tab')).toBeNull();
  });

  it('opens on the overview with real counts and next steps', async () => {
    route(true);
    at('/me/profile');
    expect(await screen.findByText('2 of 3')).toBeTruthy();
    expect(screen.getByText('Entries checked by staff')).toBeTruthy();
    expect(await screen.findByText('Opportunities referred')).toBeTruthy();
    expect(await screen.findByText(/Interview for/)).toBeTruthy();
    expect(
      screen.getByText(/You are not open for new opportunities/),
    ).toBeTruthy();
    expect(
      screen.getByText(/1 of your CV entries are not checked/),
    ).toBeTruthy();
    expect(screen.getByText('1 of 2 checked')).toBeTruthy();
    expect(screen.queryByText('profile editor')).toBeNull();
  });

  it('shows the CV on its tab, and "Complete my CV" links land there', async () => {
    route(true);
    at('/me/profile?tab=cv&cv=edit');
    expect(await screen.findByText('profile editor')).toBeTruthy();
    expect(
      screen.getByRole('tab', { name: 'My CV' }).getAttribute('aria-selected'),
    ).toBe('true');
  });

  it('switches tabs without leaving the page', async () => {
    route(true);
    at('/me/profile');
    const tab = await screen.findByRole('tab', { name: 'My CV' });
    fireEvent.mouseDown(tab);
    fireEvent.click(tab);
    expect(await screen.findByText('profile editor')).toBeTruthy();
  });
});
