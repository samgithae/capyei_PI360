import { fireEvent, render, screen } from '@testing-library/react';
import { HelmetProvider } from 'react-helmet-async';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  CONSENT_TEXT,
  PRIVACY_TEXT,
  RegisterPage,
  TERMS_TEXT,
} from './register-page';
import { RegisterVerifyPage } from './register-verify-page';

const post = vi.fn();
vi.mock('@/lib/api', () => {
  class ApiError extends Error {
    status: number;
    constructor(status: number, message: string) {
      super(message);
      this.status = status;
    }
  }
  return {
    // A reply of { fail: <status> } becomes a thrown ApiError, so the mock never holds a
    // rejected promise of its own.
    post: async (...a: unknown[]) => {
      const r = (await post(...a)) as { fail?: number } | undefined;
      if (r?.fail) throw new ApiError(r.fail, 'Not found');
      return r;
    },
    ApiError,
  };
});

const wrap = (ui: React.ReactNode) =>
  render(
    <HelmetProvider>
      <MemoryRouter>{ui}</MemoryRouter>
    </HelmetProvider>,
  );

const fill = () => {
  const set = (label: string, value: string) =>
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  set('First name', 'Test');
  set('Last name', 'Person');
  set('Date of birth', '2004-03-01');
  set('E-mail', 'test@example.org');
};

const tickAll = () =>
  screen.getAllByRole('checkbox').forEach((c) => fireEvent.click(c));

describe('RegisterPage', () => {
  beforeEach(() => post.mockReset());

  it('needs the consent tick before sending', async () => {
    wrap(<RegisterPage />);
    fill();
    fireEvent.click(screen.getByLabelText(PRIVACY_TEXT));
    fireEvent.click(screen.getByLabelText(TERMS_TEXT));
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(
      await screen.findByText('You need to agree to continue.'),
    ).toBeTruthy();
    expect(post).not.toHaveBeenCalled();
  });

  it('needs the Privacy Policy and Terms ticked too', async () => {
    wrap(<RegisterPage />);
    fill();
    fireEvent.click(screen.getByLabelText(CONSENT_TEXT));
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(await screen.findByText(/Accept the Privacy Policy/)).toBeTruthy();
    expect(post).not.toHaveBeenCalled();
  });

  it('shows the same check-your-e-mail message after sending', async () => {
    post.mockResolvedValue({});
    wrap(<RegisterPage />);
    fill();
    tickAll();
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(await screen.findByText(/we have sent a link/)).toBeTruthy();
    expect(post).toHaveBeenCalledWith(
      '/registrations/submit',
      expect.objectContaining({ consent: true, email: 'test@example.org' }),
    );
  });

  it('says sign-up is not open when the switch is off', async () => {
    post.mockResolvedValue({ fail: 404 });
    wrap(<RegisterPage />);
    fill();
    tickAll();
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }));
    await vi.waitFor(() =>
      expect(screen.getByText(/Sign-up is not open yet/)).toBeTruthy(),
    );
  });
});

describe('RegisterVerifyPage', () => {
  beforeEach(() => post.mockReset());

  it('asks for a password, opens the account and points to sign in', async () => {
    window.location.hash = '#token=abc';
    post.mockImplementation((path: string) =>
      Promise.resolve(
        path === '/registrations/verify/check'
          ? { needs_password: true, name: 'Amina' }
          : { account: 'created' },
      ),
    );
    wrap(<RegisterVerifyPage />);
    fireEvent.change(await screen.findByLabelText('Choose a password'), {
      target: { value: 'a-strong-pass-1' },
    });
    fireEvent.change(screen.getByLabelText('Type it again'), {
      target: { value: 'a-strong-pass-1' },
    });
    fireEvent.click(
      screen.getByRole('button', { name: 'Confirm and open my account' }),
    );
    expect(await screen.findByText(/account is open/)).toBeTruthy();
    expect(screen.getByText(/Waiting confirmation/)).toBeTruthy();
    expect(post).toHaveBeenCalledWith('/registrations/verify', {
      token: 'abc',
      password: 'a-strong-pass-1',
    });
  });

  it('only confirms when the address already has an account', async () => {
    window.location.hash = '#token=abc';
    post.mockImplementation((path: string) =>
      Promise.resolve(
        path === '/registrations/verify/check'
          ? { needs_password: false, name: '' }
          : { account: 'existing' },
      ),
    );
    wrap(<RegisterVerifyPage />);
    expect(await screen.findByText(/already has an account/)).toBeTruthy();
  });

  it('rejects a link with no token without calling the server', () => {
    window.location.hash = '';
    wrap(<RegisterVerifyPage />);
    expect(screen.getByText(/not complete/)).toBeTruthy();
    expect(post).not.toHaveBeenCalled();
  });
});
