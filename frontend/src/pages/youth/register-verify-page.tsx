import { FormEvent, useEffect, useState } from 'react';
import { Helmet } from 'react-helmet-async';
import { Link } from 'react-router';
import { ApiError, post } from '@/lib/api';
import { Alert, AlertTitle } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { AuthShell } from './auth-shell';

type Phase = 'checking' | 'password' | 'done' | 'existing' | 'invalid';

/** Landing page for the sign-up e-mail link. The one-time token is in the URL fragment (never
 * sent to a server log). The youth chooses a password here; that confirms the e-mail and opens
 * their account straight away, so they can sign in and complete their profile while CAP-YEI
 * reviews it ("Waiting confirmation"). An address that already has an account only confirms. */
export function RegisterVerifyPage() {
  const [token] = useState(() =>
    new URLSearchParams(window.location.hash.replace(/^#/, '')).get('token'),
  );
  const [phase, setPhase] = useState<Phase>(token ? 'checking' : 'invalid');
  const [message, setMessage] = useState(
    token ? '' : 'This link is not complete. Please sign up again.',
  );
  const [name, setName] = useState('');
  const [password, setPassword] = useState('');
  const [again, setAgain] = useState('');
  const [busy, setBusy] = useState(false);

  const confirm = async (pw = '') => {
    const r = await post<{ account: 'created' | 'existing' | 'none' }>(
      '/registrations/verify',
      { token, password: pw },
    );
    setPhase(r.account === 'created' ? 'done' : 'existing');
  };

  useEffect(() => {
    if (!token) return;
    post<{ needs_password: boolean; name: string }>(
      '/registrations/verify/check',
      { token },
    )
      .then((r) => {
        setName(r.name);
        if (r.needs_password) setPhase('password');
        else return confirm();
      })
      .catch((e) => {
        setMessage(e instanceof ApiError ? e.message : 'Could not check link.');
        setPhase('invalid');
      });
    window.history.replaceState(null, '', window.location.pathname);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (password !== again) return setMessage('The two passwords differ.');
    setBusy(true);
    setMessage('');
    try {
      await confirm(password);
    } catch (err) {
      setMessage(
        err instanceof ApiError ? err.message : 'Could not set the password.',
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Confirm your e-mail">
      <Helmet>
        <title>Confirm your e-mail | PI 360</title>
      </Helmet>
      {phase === 'checking' && (
        <p role="status" className="text-center text-sm">
          Checking your link...
        </p>
      )}
      {phase === 'password' && (
        <form onSubmit={submit} className="space-y-3">
          <p className="text-sm">
            {name ? `Welcome, ${name}. ` : ''}Choose a password to confirm your
            e-mail and open your account. Your sign-in name is your e-mail
            address.
          </p>
          <div className="space-y-1.5">
            <Label htmlFor="pw">Choose a password</Label>
            <Input
              id="pw"
              type="password"
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="pw2">Type it again</Label>
            <Input
              id="pw2"
              type="password"
              autoComplete="new-password"
              value={again}
              onChange={(e) => setAgain(e.target.value)}
            />
          </div>
          {message && (
            <p role="alert" className="text-sm text-destructive">
              {message}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={busy || !password}>
            Confirm and open my account
          </Button>
        </form>
      )}
      {phase === 'done' && (
        <div className="space-y-3">
          <Alert variant="success" appearance="light" role="status">
            <AlertTitle>
              Your e-mail is confirmed and your account is open.
            </AlertTitle>
          </Alert>
          <p className="text-sm">
            Sign in now and complete your profile: your details, education,
            skills and work experience make up your CV. Then submit it for
            review. Until a CAP-YEI officer confirms you, your status shows as
            "Waiting confirmation".
          </p>
          <Button asChild className="w-full">
            <Link to="/login">Sign in</Link>
          </Button>
        </div>
      )}
      {phase === 'existing' && (
        <Alert variant="success" appearance="light" role="status">
          <AlertTitle>
            Thank you, your e-mail is confirmed. This address already has an
            account, so a CAP-YEI officer will check your details and be in
            touch.
          </AlertTitle>
        </Alert>
      )}
      {phase === 'invalid' && (
        <Alert variant="destructive" appearance="light" role="alert">
          <AlertTitle>{message}</AlertTitle>
        </Alert>
      )}
    </AuthShell>
  );
}
