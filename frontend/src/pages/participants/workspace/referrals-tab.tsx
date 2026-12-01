import { useState } from 'react';
import { useAuth } from '@/auth/auth-context';
import { YouthCasework } from '@/pages/cases/youth-casework';
import { Send } from 'lucide-react';
import { Link } from 'react-router';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { DataCard } from '@/components/data-card';
import { StatusBadge } from '@/components/shared/status-badge';
import { EmptyState, ErrorState, LoadingState } from '@/components/states';
import { useParticipantPlacements, useParticipantReferrals } from './queries';
import { isOpenStage } from './readiness';
import { StatTile } from './stat-tile';
import { shortDate, type Detail } from './types';

type Filter = 'all' | 'active' | 'interview' | 'selected' | 'placed';
const FILTERS: {
  key: Filter;
  label: string;
  match: (stage: string) => boolean;
}[] = [
  { key: 'all', label: 'Total referrals', match: () => true },
  { key: 'active', label: 'Active', match: isOpenStage },
  { key: 'interview', label: 'At interview', match: (s) => s === 'interview' },
  { key: 'selected', label: 'Selected', match: (s) => s === 'selected' },
  { key: 'placed', label: 'Placed', match: (s) => s === 'placed' },
];

/** Where the youth works now, from recorded or imported placements (not from referral stages). */
function CurrentPlacement({ id }: { id: string }) {
  const q = useParticipantPlacements(id);
  if (q.isError)
    return (
      <div className="p-5">
        <ErrorState error={q.error} onRetry={() => void q.refetch()} />
      </div>
    );
  if (!q.data)
    return (
      <div className="p-5">
        <LoadingState rows={1} />
      </div>
    );
  const now = q.data.results.filter((x) => x.current);
  if (now.length === 0)
    return (
      <p className="p-5 text-sm text-muted-foreground">
        Not in a placement now.
        {q.data.results.length > 0 &&
          ` ${q.data.results.length} earlier placement${q.data.results.length === 1 ? '' : 's'} listed under Placements below.`}
      </p>
    );
  return (
    <ul className="divide-y divide-border text-sm">
      {now.map((x) => (
        <li
          key={x.id}
          className="flex flex-wrap items-start justify-between gap-2 p-4"
        >
          <div className="min-w-0 space-y-0.5">
            <p className="font-medium break-words">
              {x.designation || x.pathway_label}
              {x.employer && (
                <span className="font-normal text-muted-foreground">
                  {' '}
                  at {x.employer}
                </span>
              )}
            </p>
            <p className="text-xs text-muted-foreground">
              {[
                x.pathway_label,
                x.start_date ? `since ${shortDate(x.start_date)}` : '',
              ]
                .filter(Boolean)
                .join(' · ')}
            </p>
          </div>
          <Badge
            variant={x.verified ? 'success' : 'warning'}
            appearance="light"
            size="sm"
          >
            {x.verified ? 'Verified' : 'Not verified yet'}
          </Badge>
        </li>
      ))}
    </ul>
  );
}

/** Every referral of this youth with its stage, plus the placement and casework around them. */
export function ReferralsTab({
  p,
  onRefer,
}: {
  p: Detail;
  onRefer: () => void;
}) {
  const { can } = useAuth();
  const q = useParticipantReferrals(p.id);
  const [filter, setFilter] = useState<Filter>('all');
  const canRefer = can('referrals.edit') && !p.archived;
  if (!can('referrals.view'))
    return (
      <EmptyState
        title="Not available for your role"
        hint="Your role cannot see referrals."
      />
    );
  if (q.isError)
    return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  if (!q.data) return <LoadingState />;
  const all = q.data.results;
  const match = FILTERS.find((f) => f.key === filter)!.match;
  const rows = all.filter((r) => match(r.stage));

  return (
    <div className="space-y-5">
      <section
        aria-label="Referral summary"
        className="grid grid-cols-2 gap-3 sm:grid-cols-5"
      >
        {FILTERS.map((f) => (
          <StatTile
            key={f.key}
            label={f.label}
            value={
              f.key === 'all'
                ? q.data.total
                : all.filter((r) => f.match(r.stage)).length
            }
            tone={f.key === 'placed' ? 'success' : undefined}
            active={filter === f.key}
            onClick={() => setFilter(filter === f.key ? 'all' : f.key)}
          />
        ))}
      </section>

      {can('placements.view') && (
        <DataCard title="Current placement">
          <CurrentPlacement id={p.id} />
        </DataCard>
      )}

      <DataCard
        title="Referral history"
        description={
          q.data.total > all.length
            ? `Showing the latest ${all.length} of ${q.data.total}.`
            : undefined
        }
        toolbar={
          canRefer && (
            <Button size="sm" onClick={onRefer}>
              <Send /> Refer to Opportunity
            </Button>
          )
        }
      >
        {all.length === 0 ? (
          <div className="p-5">
            <EmptyState
              title="Not referred to any opportunity yet"
              hint="Referrals made for this youth will appear here with their stage."
            />
          </div>
        ) : rows.length === 0 ? (
          <p className="p-5 text-sm text-muted-foreground">
            No referrals at this stage.{' '}
            <Button
              variant="ghost"
              size="sm"
              className="h-auto p-0 align-baseline text-primary"
              onClick={() => setFilter('all')}
            >
              Show all
            </Button>
          </p>
        ) : (
          <>
            {/* A phone gets one card per referral; seven columns do not fit. */}
            <ul className="divide-y divide-border text-sm md:hidden">
              {rows.map((r) => (
                <li key={r.id} className="space-y-1 p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <Link
                      className="min-w-0 font-medium break-words hover:text-primary"
                      to={`/referrals/${r.id}`}
                    >
                      {r.opportunity}
                    </Link>
                    <StatusBadge status={r.stage} label={r.stage_label} />
                  </div>
                  <p className="break-words text-muted-foreground">
                    {[
                      r.employer,
                      (r.opportunity_counties ?? []).join(', '),
                      (r.opportunity_sectors ?? []).join(', '),
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </p>
                  {r.reason && (
                    <p className="text-xs text-muted-foreground">{r.reason}</p>
                  )}
                  <p className="text-xs text-muted-foreground">
                    Referred {shortDate(r.referred_at) || 'not yet'} · updated{' '}
                    {shortDate(r.updated_at)}
                  </p>
                </li>
              ))}
            </ul>
            <div className="hidden md:block">
              <Table>
                <TableHeader>
                  <TableRow className="bg-muted/40">
                    <TableHead>Opportunity</TableHead>
                    <TableHead>Employer</TableHead>
                    <TableHead>County</TableHead>
                    <TableHead>Sector</TableHead>
                    <TableHead>Stage</TableHead>
                    <TableHead>Referred</TableHead>
                    <TableHead>Updated</TableHead>
                    <TableHead>
                      <span className="sr-only">Actions</span>
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((r) => (
                    <TableRow key={r.id}>
                      <TableCell className="font-medium">
                        {r.opportunity}
                      </TableCell>
                      <TableCell>{r.employer}</TableCell>
                      <TableCell>
                        {(r.opportunity_counties ?? []).join(', ')}
                      </TableCell>
                      <TableCell>
                        {(r.opportunity_sectors ?? []).join(', ')}
                      </TableCell>
                      <TableCell>
                        <StatusBadge status={r.stage} label={r.stage_label} />
                        {r.reason && (
                          <p className="mt-1 text-xs text-muted-foreground">
                            {r.reason}
                          </p>
                        )}
                      </TableCell>
                      <TableCell>{shortDate(r.referred_at)}</TableCell>
                      <TableCell>{shortDate(r.updated_at)}</TableCell>
                      <TableCell>
                        <Button asChild size="sm" variant="ghost">
                          <Link
                            to={`/referrals/${r.id}`}
                            aria-label={`View referral to ${r.opportunity}`}
                          >
                            View
                          </Link>
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </>
        )}
      </DataCard>
      <YouthCasework id={p.id} name={p.name} archived={p.archived} />
    </div>
  );
}
