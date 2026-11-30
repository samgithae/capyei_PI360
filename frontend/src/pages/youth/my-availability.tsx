import { errorText } from '@/pages/cases/case-shared';
import type { Availability } from '@/pages/participants/workspace/availability-card';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '@/lib/api';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { DataCard } from '@/components/data-card';
import { StatusBadge } from '@/components/shared/status-badge';

/** The youth's own choice about being put forward for new opportunities (D-073). */
export function MyAvailability() {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ['youth-availability'],
    queryFn: () => api<Availability>('/youth/availability'),
  });
  const save = useMutation({
    mutationFn: (open: boolean) =>
      api<Availability>('/youth/availability', {
        method: 'PUT',
        body: JSON.stringify({ open }),
      }),
    onSuccess: (r) => qc.setQueryData(['youth-availability'], r),
  });
  const a = q.data;
  if (!a) return null;
  return (
    <DataCard title="Open for new opportunities">
      <div className="space-y-3 p-4 text-sm">
        <p className="flex items-center gap-2">
          <StatusBadge status={a.open ? 'open' : 'closed'} />
          {a.source === 'placement' && (
            <span className="text-muted-foreground">
              Switched off when you were placed. Turn it on when you want new
              opportunities.
            </span>
          )}
          {a.source === 'officer' && (
            <span className="text-muted-foreground">
              Set by your officer{a.reason ? `: ${a.reason}` : ''}
            </span>
          )}
        </p>
        <p className="text-muted-foreground">
          When this is closed your officer will not suggest you for new
          opportunities. Referrals you already have are not changed.
        </p>
        <div className="flex items-center gap-2">
          <Switch
            id="my-availability-toggle"
            checked={a.open}
            disabled={save.isPending}
            onCheckedChange={(v) => save.mutate(v)}
          />
          <Label htmlFor="my-availability-toggle">
            Suggest me for opportunities: {a.open ? 'On' : 'Off'}
          </Label>
        </div>
        {save.isError && (
          <p role="alert" className="text-destructive">
            {errorText(save.error)}
          </p>
        )}
      </div>
    </DataCard>
  );
}
