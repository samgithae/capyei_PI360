import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { MyDisabilityCard } from './my-disability';

const { api } = vi.hoisted(() => ({ api: vi.fn() }));
vi.mock('@/lib/api', () => ({
  api: (...a: unknown[]) => api(...a),
  ApiError: class extends Error {},
}));
vi.mock('sonner', () => ({ toast: { success: vi.fn() } }));

const show = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MyDisabilityCard />
    </QueryClientProvider>,
  );

describe('MyDisabilityCard', () => {
  beforeEach(() => api.mockReset());

  it('shows the card with its explanation and no "prefer not to say"', async () => {
    api.mockResolvedValue({ disability: 'not_recorded', description: '' });
    show();
    expect(await screen.findByText('Disability and support')).toBeTruthy();
    expect(screen.queryByText(/prefer not/i)).toBeNull();
    expect(
      (screen.getByRole('button', { name: 'Save answer' }) as HTMLButtonElement)
        .disabled,
    ).toBe(true);
  });

  it('shows the description box for Yes and saves the answer', async () => {
    api.mockResolvedValueOnce({ disability: 'yes', description: 'Step-free' });
    show();
    const box = (await screen.findByLabelText(
      /Describe it/,
    )) as HTMLInputElement;
    expect(box.value).toBe('Step-free');
    api.mockResolvedValueOnce({ disability: 'yes', description: 'Ramp' });
    fireEvent.change(box, { target: { value: 'Ramp' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save answer' }));
    await waitFor(() =>
      expect(api).toHaveBeenLastCalledWith(
        '/youth/disability',
        expect.objectContaining({ method: 'PUT' }),
      ),
    );
  });
});
