import { useState } from 'react';
import { useAuth } from '@/auth/auth-context';
import { errorText } from '@/pages/cases/case-shared';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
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

/** Open for opportunities (D-073). Closed youth are not suggested for jobs. */
export function AvailabilityCard({ participantId }: { participantId: string }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const key = ['availability', participantId];
  const q = useQuery({
    queryKey: key,
    queryFn: () =>
      api<Availability>(`/participants/${participantId}/availability`),
  });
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
      qc.setQueryData(key, r);
      qc.invalidateQueries({ queryKey: ['opportunity-suggestions'] });
      setOpen(false);
    },
    onError: (e) => setError(errorText(e)),
  });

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
        <div className="flex items-center gap-2">
          <Switch
            id="availability-toggle"
            checked={a.open}
            disabled={!can('participants.edit')}
            onCheckedChange={() => {
              setReason('');
              setError('');
              setOpen(true);
            }}
          />
          <Label htmlFor="availability-toggle">
            Open for opportunities: {a.open ? 'On' : 'Off'}
          </Label>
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
            <Label htmlFor="availability-reason">Reason</Label>
            <Input
              id="availability-reason"
              maxLength={300}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </div>
        </FormModal>
      </CardContent>
    </Card>
  );
}
