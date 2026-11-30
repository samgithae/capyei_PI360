import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { ApiError, post } from '@/lib/api';
import { Button } from '@/components/ui/button';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { DataCard } from '@/components/data-card';
import { ExitFeedbackForm } from './exit-feedback-form';
import type { MyPlacement } from './journey';

/** "I changed jobs": tells staff to take a look. Nothing on the record changes by itself. */
export function JobChangeCard({
  leaving = [],
}: {
  leaving?: MyPlacement['placements'];
}) {
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [sent, setSent] = useState(false);
  const send = useMutation({
    mutationFn: () => post('/youth/job-change', { note }),
    onSuccess: () => setSent(true),
    onError: (e) =>
      setError(e instanceof ApiError ? e.message : 'Could not send.'),
  });

  return (
    <DataCard title="Did something change?">
      {sent ? (
        <div>
          <p role="status" className="p-5 text-sm">
            Thank you. A staff member will look at it and update your record.
          </p>
          {leaving.map((p) => (
            <div key={p.id}>
              <p className="border-t px-5 pt-4 text-sm font-medium">
                Tell us about the job you left: {p.designation || 'Placement'}
                {p.employer && ` at ${p.employer}`}
              </p>
              <ExitFeedbackForm placementId={p.id} />
            </div>
          ))}
        </div>
      ) : (
        <form
          className="space-y-3 p-5"
          onSubmit={(e) => {
            e.preventDefault();
            setError('');
            send.mutate();
          }}
        >
          <p className="text-sm">
            If you have changed jobs or stopped working, tell us. A staff member
            will check and update your record.
          </p>
          <div className="space-y-1.5">
            <Label htmlFor="job-change-note">What changed? (optional)</Label>
            <Textarea
              id="job-change-note"
              maxLength={500}
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </div>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <Button type="submit" disabled={send.isPending}>
            I changed jobs
          </Button>
        </form>
      )}
    </DataCard>
  );
}
