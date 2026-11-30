import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AssessmentCard } from './assessment-card';

const api = vi.fn();
let permissions: string[] = [];
vi.mock('@/lib/api', () => ({
  api: (...a: unknown[]) => api(...a),
  ApiError: class extends Error {},
}));
vi.mock('@/auth/auth-context', () => ({
  useAuth: () => ({ can: (p: string) => permissions.includes(p) }),
}));

const result = {
  categories: [
    { code: 'time', label: 'Time management', mean: 4, answered: 1, of: 3 },
  ],
  total: 4,
  answered: 1,
  of: 26,
};
const body = (withCurrent: boolean) => ({
  instrument: [
    {
      code: 'time',
      label: 'Time management',
      criteria: [{ code: 'time.regular', label: 'Regular attendance' }],
    },
  ],
  scale: [1, 5],
  draft: null,
  history: withCurrent
    ? [
        {
          id: 'a1',
          status: 'submitted',
          round: 1,
          assessed_on: '2026-11-01',
          assessor: 'Pat',
          comment: '',
          reason: '',
          scores: { 'time.regular': 4 },
          result,
        },
      ]
    : [],
});

function show() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <AssessmentCard participantId="p1" />
    </QueryClientProvider>,
  );
}

describe('AssessmentCard', () => {
  beforeEach(() => {
    api.mockReset();
    permissions = ['ydm.view'];
  });

  it('shows the score with how many criteria were completed', async () => {
    api.mockResolvedValue(body(true));
    show();
    expect(
      await screen.findByText('4.0 of 5 (1 of 26 criteria completed)'),
    ).toBeTruthy();
    expect(screen.queryByText('Record assessment')).toBeNull();
  });

  it('says plainly when there is no assessment', async () => {
    api.mockResolvedValue(body(false));
    show();
    expect(await screen.findByText(/No assessment yet/)).toBeTruthy();
  });

  it('lets an assessor submit and needs a reason to correct', async () => {
    permissions = ['ydm.view', 'ydm.assess'];
    api.mockResolvedValue(body(true));
    show();
    fireEvent.click(await screen.findByText('Correct this assessment'));
    fireEvent.click(await screen.findByText('Save correction'));
    expect(
      await screen.findByText('Say why you are correcting this.'),
    ).toBeTruthy();
    await waitFor(() =>
      expect(api).not.toHaveBeenCalledWith(
        '/assessments/a1/correct',
        expect.anything(),
      ),
    );
  });
});
