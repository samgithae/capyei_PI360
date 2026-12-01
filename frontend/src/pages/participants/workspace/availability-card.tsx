import { useId, useState } from 'react';
import { useAuth } from '@/auth/auth-context';
import { errorText } from '@/pages/cases/case-shared';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BriefcaseBusiness } from 'lucide-react';
import { api } from '@/lib/api';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { FormModal } from '@/components/shared/modals';

export interface Availability {
  open: boolean;
  source: 'default' | 'youth' | 'officer' | 'placement';
  reason: string;
  set_at: string | null;
  stale: boolean;
  open_referrals: number;
}

/** What the current value rests on, in words a person can read. */
export function sourceText(a: Availability) {
  if (a.source === 'youth') return 'chosen by the youth';
  if (a.source === 'officer') return 'set by an officer';
  if (a.source === 'placement')
    return 'switched off when placed; the youth turns it on';
  return 'open unless the youth or an officer closes it';
}

function useAvailability(participantId: string) {
  return useQuery({
    queryKey: ['availability', participantId],
    queryFn: () =>
      api<Availability>(`/participants/${participantId}/availability`),
  });
}

/**
 * The Open for opportunities switch with its reason dialog. Used on the Account card and, compact,
 * in the review strip under the youth's name; both read the same query, so they stay in step.
 */
export function AvailabilityToggle({
  participantId,
  compact = false,
}: {
  participantId: string;
  compact?: boolean;
}) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const id = useId();
  const q = useAvailability(participantId);
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');
  const a = q.data;
  const next = a ? !a.open : true;

  const save = useMutation({
    mutationFn: () =>
      api<Availability>(`/participants/${participantId}/availability`, {
        method: 'PUT',
        body: JSON.stringify({ open: next, reason: reason.trim() }),
      }),
    onSuccess: (r) => {
      qc.setQueryData(['availability', participantId], r);
      qc.invalidateQueries({ queryKey: ['opportunity-suggestions'] });
      setOpen(false);
    },
    onError: (e) => setError(errorText(e)),
  });

  if (!a) return null;
  const toggle = (
    <Switch
      id={id}
      checked={a.open}
      disabled={!can('participants.edit')}
      onCheckedChange={() => {
        setReason('');
        setError('');
        setOpen(true);
      }}
    />
  );
  return (
    <>
      <div
        className="flex items-center gap-2"
        title={
          compact
            ? `${a.open ? 'Open' : 'Closed'}: ${sourceText(a)}`
            : undefined
        }
      >
        {compact && (
          <BriefcaseBusiness
            aria-hidden
            className={
              a.open ? 'size-4 text-success' : 'size-4 text-muted-foreground'
            }
          />
        )}
        {!compact && toggle}
        <Label
          htmlFor={id}
          className={compact ? 'text-sm font-normal' : undefined}
        >
          {compact
            ? 'Open for opportunities'
            : `Open for opportunities: ${a.open ? 'On' : 'Off'}`}
        </Label>
        {compact && toggle}
      </div>
      <FormModal
        open={open}
        onOpenChange={setOpen}
        title={next ? 'Open for opportunities' : 'Close for opportunities'}
        description={
          !next && a.open_referrals > 0
            ? `This youth has ${a.open_referrals} referral${a.open_referrals === 1 ? '' : 's'} still open. They stay open; check them.`
            : 'The change is recorded with your name and the reason.'
        }
        pending={save.isPending}
        error={error}
        onSubmit={() => {
          if (!reason.trim()) {
            setError('Say why you are changing this.');
            return;
          }
          setError('');
          save.mutate();
        }}
      >
        <div className="space-y-1.5">
          <Label htmlFor={`${id}-reason`}>Reason</Label>
          <Input
            id={`${id}-reason`}
            maxLength={300}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </div>
      </FormModal>
    </>
  );
}

/** Open for opportunities (D-073). Closed youth are not suggested for jobs. */
export function AvailabilityCard({ participantId }: { participantId: string }) {
  const a = useAvailability(participantId).data;
  if (!a) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Open for opportunities</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={a.open ? 'success' : 'secondary'}>
            {a.open ? 'Open' : 'Closed'}
          </Badge>
          <span className="text-muted-foreground">{sourceText(a)}</span>
        </div>
        {a.reason && <p>Reason: {a.reason}</p>}
        {a.stale && (
          <p className="text-muted-foreground">
            This choice has not been changed for a long time. Check it is still
            right.
          </p>
        )}
        {!a.open && (
          <p className="text-muted-foreground">
            A closed youth is not suggested for new opportunities. Existing
            referrals are not changed.
          </p>
        )}
        <AvailabilityToggle participantId={participantId} />
      </CardContent>
    </Card>
  );
}
