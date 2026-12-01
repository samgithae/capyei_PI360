import { useState } from 'react';
import { useAuth } from '@/auth/auth-context';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { LifeBuoy } from 'lucide-react';
import { Link } from 'react-router';
import { toast } from 'sonner';
import { api, ApiError } from '@/lib/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { DataCard } from '@/components/data-card';
import { FormModal } from '@/components/shared/modals';
import { SelectField } from '@/components/shared/select-field';
import { ErrorState, LoadingState } from '@/components/states';
import { shortDate } from './types';

interface Flag {
  code: string;
  label: string;
  detail: string;
  days: number;
}
export interface Support {
  flags: Flag[];
  last_review: {
    outcome: string;
    outcome_label: string;
    note: string;
    by: string;
    at: string;
  } | null;
  paused_until: string | null;
  numbers: Record<string, number>;
  outcomes: Record<string, string>;
  not_captured: string[];
}

/**
 * Module A support flags for one youth: the same plain facts the Support priority queue uses
 * (no score). A recent review pauses the flag in the queue but not here, so whoever opens the
 * profile sees both the concern and what was done about it.
 */
export function SupportCard({ participantId }: { participantId: string }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [outcome, setOutcome] = useState('contacted');
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const key = ['participant-support', participantId];
  const q = useQuery({
    queryKey: key,
    queryFn: () => api<Support>(`/participants/${participantId}/support`),
    retry: false,
  });
  const review = useMutation({
    mutationFn: () =>
      api(`/participants/${participantId}/support-review`, {
        method: 'POST',
        body: JSON.stringify({
          outcome,
          note,
          flags: q.data?.flags.map((f) => f.code) ?? [],
        }),
      }),
    onSuccess: () => {
      toast.success('Review recorded.');
      setOpen(false);
      void qc.invalidateQueries({ queryKey: key });
      void qc.invalidateQueries({ queryKey: ['support-queue'] });
    },
    onError: (e) =>
      setError(e instanceof ApiError ? e.message : 'Could not save.'),
  });

  if (q.isError)
    return (
      <DataCard title="Support priority">
        <ErrorState error={q.error} onRetry={() => void q.refetch()} />
      </DataCard>
    );
  if (!q.data)
    return (
      <DataCard title="Support priority">
        <LoadingState />
      </DataCard>
    );
  const d = q.data;
  const last = d.last_review;

  return (
    <DataCard
      title="Support priority"
      toolbar={
        can('referrals.edit') && d.flags.length > 0 ? (
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              setError('');
              setOutcome('contacted');
              setNote('');
              setOpen(true);
            }}
          >
            Mark reviewed
          </Button>
        ) : undefined
      }
    >
      <div className="space-y-3 p-5 text-sm">
        {d.flags.length === 0 ? (
          <p className="flex items-center gap-2 text-muted-foreground">
            <LifeBuoy className="size-4" aria-hidden />
            No support flags. None of the checks applies to this youth now.
          </p>
        ) : (
          <ul className="space-y-1.5">
            {d.flags.map((f) => (
              <li key={f.code} className="flex flex-wrap items-baseline gap-2">
                <Badge variant="warning" appearance="light" size="sm">
                  {f.label}
                </Badge>
                <span className="text-muted-foreground">{f.detail}</span>
              </li>
            ))}
          </ul>
        )}
        {last && (
          <p className="rounded-md bg-muted/50 p-3">
            <span className="font-medium">Last review:</span>{' '}
            {last.outcome_label}, {shortDate(last.at)}
            {last.by && ` by ${last.by}`}.
            {last.note && (
              <span className="block break-words text-muted-foreground">
                {last.note}
              </span>
            )}
            {d.paused_until && d.flags.length > 0 && (
              <span className="block text-xs text-muted-foreground">
                Hidden from the Support priority queue until{' '}
                {shortDate(d.paused_until)}.
              </span>
            )}
          </p>
        )}
        <p className="text-xs text-muted-foreground">
          A flag is a fact, not a score. Not checked yet because PI 360 does not
          hold the data: {d.not_captured.join('; ')}.{' '}
          <Link className="text-primary hover:underline" to="/support">
            Open the Support priority queue
          </Link>
        </p>
      </div>
      <FormModal
        open={open}
        onOpenChange={setOpen}
        title="Record a support review"
        description="Say what you did. The flag leaves the queue for a few days, then returns if it still applies."
        submitLabel="Record review"
        pending={review.isPending}
        error={error}
        onSubmit={() => {
          setError('');
          review.mutate();
        }}
      >
        <div className="space-y-3">
          <SelectField
            label="What did you do?"
            value={outcome}
            options={Object.entries(d.outcomes).map(([id, name]) => ({
              id,
              name,
            }))}
            onChange={setOutcome}
          />
          <div className="space-y-1">
            <Label htmlFor="support-note">
              Note{outcome === 'no_action' ? ' (required)' : ' (optional)'}
            </Label>
            <Textarea
              id="support-note"
              value={note}
              maxLength={500}
              onChange={(e) => setNote(e.target.value)}
            />
          </div>
        </div>
      </FormModal>
    </DataCard>
  );
}
