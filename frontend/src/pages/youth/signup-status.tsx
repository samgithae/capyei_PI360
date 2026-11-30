import { useState } from 'react';
import { COMPLETE_CV_PATH } from '@/pages/participants/cv/cv-completion';
import type { CvDoc } from '@/pages/participants/cv/cv-types';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Clock, Send } from 'lucide-react';
import { Link } from 'react-router';
import { ApiError, post } from '@/lib/api';
import { Button } from '@/components/ui/button';

/** Where a self-registered youth stands until CAP-YEI staff confirm them. `null` once confirmed. */
export interface Signup {
  status: 'in_progress' | 'submitted' | 'rejected';
  label: string;
  submitted_at: string | null;
  can_submit: boolean;
}

/**
 * The "Waiting confirmation" card. Before submitting, it asks the youth to finish their profile
 * and CV first (officers confirm, then match from what is there); submitting with gaps needs a
 * second, deliberate click. After submitting it just says the profile is with CAP-YEI.
 */
export function SignupStatus({
  signup,
  cv,
  onProfilePage = false,
}: {
  signup: Signup;
  cv?: CvDoc;
  onProfilePage?: boolean;
}) {
  const qc = useQueryClient();
  const [warned, setWarned] = useState(false);
  const submit = useMutation({
    mutationFn: () => post('/youth/signup/submit'),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['youth-me'] }),
  });
  const percent = cv?.completeness?.percent ?? 0;
  const missing = cv?.completeness?.missing ?? [];
  const complete = percent >= 100;

  if (signup.status === 'rejected') return null;

  return (
    <section
      aria-label="Registration status"
      className="space-y-3 rounded-lg border p-5"
    >
      <div
        role="status"
        className="flex items-start gap-2 rounded-md bg-success/15 px-4 py-3 text-sm"
      >
        <Clock className="mt-0.5 size-4 shrink-0" aria-hidden />
        <p>
          <strong>Verification status:</strong> {signup.label}
          {signup.status === 'submitted'
            ? ' — your application is awaiting review.'
            : ' — complete your profile, then submit it for review.'}
        </p>
      </div>
      {signup.status === 'submitted' ? (
        <p className="text-sm">
          Thank you. Your profile was sent to CAP-YEI
          {signup.submitted_at &&
            ` on ${new Date(signup.submitted_at).toLocaleDateString()}`}
          . An officer will check it and confirm your registration; you will get
          an e-mail when they do. You can keep your profile up to date in the
          meantime.
        </p>
      ) : (
        <>
          <p className="text-sm">
            Your account is open, but CAP-YEI has not confirmed your
            registration yet.{' '}
            <strong>Please complete your profile first</strong>: your details,
            education, skills and work experience. These make up your CV, and
            officers use them to match you to opportunities. When everything is
            in, submit your profile for review.
          </p>
          {cv?.completeness && !complete && (
            <p className="text-sm text-muted-foreground">
              Your CV is {percent}% complete.
              {missing.length > 0 &&
                ` Still to add: ${missing.map((m) => m.label.toLowerCase()).join(', ')}.`}
            </p>
          )}
          {warned && !complete && (
            <p role="alert" className="text-sm font-medium">
              Your profile is not complete yet. An incomplete CV makes it harder
              for officers to match you. Submit anyway?
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            {!complete && !onProfilePage && (
              <Button asChild size="md" className="max-sm:w-full">
                <Link to={COMPLETE_CV_PATH}>Complete my profile</Link>
              </Button>
            )}
            <Button
              size="md"
              variant={complete || warned ? 'primary' : 'outline'}
              className="max-sm:w-full"
              disabled={submit.isPending || !signup.can_submit}
              onClick={() =>
                complete || warned ? submit.mutate() : setWarned(true)
              }
            >
              <Send />
              {warned && !complete ? 'Submit anyway' : 'Submit for review'}
            </Button>
          </div>
          {submit.error && (
            <p role="alert" className="text-sm text-destructive">
              {submit.error instanceof ApiError
                ? submit.error.message
                : 'Could not submit. Please try again.'}
            </p>
          )}
        </>
      )}
    </section>
  );
}
