import { FormEvent, useState } from 'react';
import { useAuth } from '@/auth/auth-context';
import { Eye, EyeOff, TriangleAlert } from 'lucide-react';
import { Helmet } from 'react-helmet-async';
import { Link, Navigate } from 'react-router';
import { ApiError, post } from '@/lib/api';
import { Alert, AlertIcon, AlertTitle } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Input, InputWrapper } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

type Step = 'credentials' | 'verify' | 'enrol';

/** Sign in: password, then the authenticator code. First-time users enrol an authenticator. */
export function LoginPage() {
  const { authenticated, login, verifyMfa, refresh } = useAuth();
  const [step, setStep] = useState<Step>('credentials');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [setupUrl, setSetupUrl] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  if (authenticated) return <Navigate to="/" replace />;

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError('');
    try {
      await fn();
    } catch (e) {
      setError(
        e instanceof ApiError ? e.message : 'Something went wrong. Try again.',
      );
    } finally {
      setBusy(false);
    }
  }

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      if (step === 'credentials') {
        const r = await login(username, password);
        if (r.status === 'mfa_required') {
          if (r.mfa_enrolled) {
            setStep('verify');
          } else {
            const s = await post<{ config_url: string }>('/auth/mfa/setup');
            setSetupUrl(s.config_url);
            setStep('enrol');
          }
        }
      } else if (step === 'verify') {
        await verifyMfa(code);
      } else {
        await post('/auth/mfa/confirm', { code });
        await refresh();
      }
      setPassword('');
    });
  };

  const title =
    step === 'credentials'
      ? 'Sign in'
      : step === 'enrol'
        ? 'Set up your authenticator'
        : 'Two-step verification';
  const subtitle =
    step === 'credentials'
      ? 'Use your PI 360 staff account.'
      : step === 'enrol'
        ? 'Add the key below to an authenticator app, then enter the code.'
        : 'Enter the 6-digit code from your authenticator app.';

  return (
    <div className="grid min-h-screen w-full lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <Helmet>
        <title>Sign in | PI 360</title>
      </Helmet>

      {/* Form side (Metronic auth/signin: card centred in its half) */}
      <div className="order-2 flex min-w-0 flex-col items-center justify-center gap-6 p-8 lg:order-1 lg:p-10">
        <Card className="w-full max-w-md overflow-hidden">
          {/* Brand stripe: the one place the full CAP palette shows */}
          <div className="flex h-1.5">
            <span className="flex-1 bg-[#fbc30f]" />
            <span className="flex-1 bg-[#da251c]" />
            <span className="flex-1 bg-[#86c127]" />
          </div>
          <CardContent className="p-8">
            <form onSubmit={submit} className="space-y-5" noValidate>
              <div className="space-y-1.5 text-center">
                <img
                  src="/media/app/cap-logo.png"
                  alt="CAP Youth Empowerment Institute, Kenya"
                  className="mx-auto mb-3 h-16 w-auto rounded-md dark:bg-white dark:p-1.5"
                />
                <div className="text-xs font-semibold uppercase tracking-wide text-primary">
                  Placement Intelligence 360
                </div>
                <h1 className="text-2xl font-semibold tracking-tight">
                  {title}
                </h1>
                <p className="text-sm text-muted-foreground">{subtitle}</p>
              </div>

              {error && (
                <Alert variant="destructive" appearance="light" role="alert">
                  <AlertIcon>
                    <TriangleAlert />
                  </AlertIcon>
                  <AlertTitle>{error}</AlertTitle>
                </Alert>
              )}
              {step === 'credentials' && (
                <>
                  <div className="space-y-2">
                    <Label htmlFor="username">Username</Label>
                    <Input
                      id="username"
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      autoComplete="username"
                      autoFocus
                      required
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="password">Password</Label>
                    <InputWrapper>
                      <Input
                        id="password"
                        type={showPassword ? 'text' : 'password'}
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        autoComplete="current-password"
                        required
                      />
                      <Button
                        type="button"
                        variant="ghost"
                        mode="icon"
                        size="sm"
                        className="-me-1.5 size-7"
                        aria-label={
                          showPassword ? 'Hide password' : 'Show password'
                        }
                        onClick={() => setShowPassword((v) => !v)}
                      >
                        {showPassword ? <EyeOff /> : <Eye />}
                      </Button>
                    </InputWrapper>
                  </div>
                </>
              )}
              {step === 'enrol' && (
                <code className="block break-all rounded-md bg-muted p-3 text-xs">
                  {setupUrl}
                </code>
              )}
              {step !== 'credentials' && (
                <div className="space-y-2">
                  <Label htmlFor="code">Authenticator code</Label>
                  <Input
                    id="code"
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    autoFocus
                    required
                  />
                </div>
              )}
              <Button type="submit" className="w-full" disabled={busy}>
                {busy
                  ? 'Please wait...'
                  : step === 'credentials'
                    ? 'Continue'
                    : 'Verify'}
              </Button>
            </form>
          </CardContent>
        </Card>
        <p className="text-center text-sm text-muted-foreground">
          Trouble signing in? Contact your PI 360 administrator.
          <br />
          Young person without an account?{' '}
          <Link to="/register" className="font-medium text-primary">
            Create your account
          </Link>
        </p>
      </div>

      {/* Branded panel (Metronic BrandedLayout: rounded, bordered, inset on desktop) */}
      <div className="order-1 flex min-w-0 flex-col overflow-hidden border-border bg-gradient-to-b from-primary/10 via-muted/40 to-background lg:order-2 lg:m-5 lg:h-[calc(100vh-2.5rem)] lg:rounded-xl lg:border">
        <div className="flex flex-col gap-3 p-8 pb-0 lg:p-12 lg:pb-0">
          <h3 className="text-2xl font-semibold text-foreground">
            Linking learning and livelihood
          </h3>
          <div className="max-w-xl text-base font-medium text-secondary-foreground">
            Import trainee data, match young people to opportunities and see{' '}
            <span className="font-semibold text-foreground">
              placement outcomes
            </span>{' '}
            across projects and counties, tracked in one place.
          </div>
        </div>
        {/* Photos fill the remaining height (no fixed crop) */}
        <div className="relative m-12 mb-0 hidden min-h-0 flex-1 overflow-hidden rounded-t-xl border border-b-0 border-border shadow-lg lg:block">
          <img
            src="/media/app/login-photos.webp"
            alt="CAP-YEI trainees at work in practical training"
            className="absolute inset-0 size-full object-cover object-top"
          />
        </div>
      </div>
    </div>
  );
}
