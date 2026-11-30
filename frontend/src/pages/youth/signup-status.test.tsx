import type { CvDoc } from '@/pages/participants/cv/cv-types';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { SignupStatus, type Signup } from './signup-status';

const post = vi.fn();
vi.mock('@/lib/api', () => ({
  post: (...a: unknown[]) => post(...a),
  api: vi.fn(),
  ApiError: class extends Error {},
}));

const wrap = (ui: React.ReactNode) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );

const waiting: Signup = {
  status: 'in_progress',
  label: 'Waiting confirmation',
  submitted_at: null,
  can_submit: true,
};
const cv = (percent: number) =>
  ({
    completeness: {
      percent,
      missing:
        percent < 100 ? [{ key: 'skills', label: 'Skills', hint: '' }] : [],
      suggestions: [],
    },
  }) as unknown as CvDoc;

describe('SignupStatus', () => {
  beforeEach(() => post.mockReset().mockResolvedValue({}));

  it('shows the waiting status and asks for the profile first', () => {
    wrap(<SignupStatus signup={waiting} cv={cv(40)} />);
    expect(screen.getByText('Verification status:')).toBeTruthy();
    expect(screen.getByText(/Waiting confirmation/)).toBeTruthy();
    expect(screen.getByText(/Still to add: skills/)).toBeTruthy();
    expect(
      screen.getByRole('link', { name: 'Complete my profile' }),
    ).toBeTruthy();
  });

  it('warns once before submitting an incomplete profile', async () => {
    wrap(<SignupStatus signup={waiting} cv={cv(40)} />);
    fireEvent.click(screen.getByRole('button', { name: 'Submit for review' }));
    expect(post).not.toHaveBeenCalled();
    expect(screen.getByText(/not complete yet/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Submit anyway' }));
    await vi.waitFor(() =>
      expect(post).toHaveBeenCalledWith('/youth/signup/submit'),
    );
  });

  it('submits a complete profile straight away', async () => {
    wrap(<SignupStatus signup={waiting} cv={cv(100)} />);
    fireEvent.click(screen.getByRole('button', { name: 'Submit for review' }));
    await vi.waitFor(() => expect(post).toHaveBeenCalled());
  });

  it('says it was sent once submitted', () => {
    wrap(
      <SignupStatus
        signup={{ ...waiting, status: 'submitted', can_submit: false }}
      />,
    );
    expect(screen.getByText(/profile was sent to CAP-YEI/)).toBeTruthy();
    expect(screen.queryByRole('button')).toBeNull();
  });
});
