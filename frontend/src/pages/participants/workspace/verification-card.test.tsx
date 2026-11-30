import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { VerificationCard } from './verification-card';

const api = vi.fn();
vi.mock('@/lib/api', () => ({
  api: (...a: unknown[]) => api(...a),
  ApiError: class extends Error {},
}));
vi.mock('@/auth/auth-context', () => ({
  useAuth: () => ({ can: () => true }),
}));

function show() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <VerificationCard participantId="p1" />
    </QueryClientProvider>,
  );
}

describe('VerificationCard', () => {
  beforeEach(() => api.mockReset());

  it('says how a verified e-mail was verified', async () => {
    api.mockResolvedValue({
      verified: true,
      via: 'signup',
      required: true,
      note: '',
    });
    show();
    expect(
      await screen.findByText(/the youth confirmed it when signing up/),
    ).toBeTruthy();
  });

  it('lets an officer record a check on an unverified e-mail', async () => {
    api.mockResolvedValue({
      verified: false,
      via: '',
      required: true,
      note: '',
    });
    show();
    expect(await screen.findByText(/left out of suggestions/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText('How did you check it?'), {
      target: { value: 'Rang them' },
    });
    fireEvent.click(screen.getByText('Record as verified'));
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        '/participants/p1/contact-verification',
        expect.objectContaining({ method: 'PUT' }),
      ),
    );
  });
});
