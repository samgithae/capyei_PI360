import { Fragment, useState } from 'react';
import { useInfiniteQuery } from '@tanstack/react-query';
import { Helmet } from 'react-helmet-async';
import { api } from '@/lib/api';
import { formatDateTime } from '@/lib/helpers';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { DataCard } from '@/components/data-card';
import { PageHeader } from '@/components/shared/page-header';
import { ErrorState, LoadingState } from '@/components/states';

export type AuditEvent = {
  id: number;
  at: string;
  actor_id: number | null;
  actor_label: string;
  action: string;
  object_type: string;
  object_id: string;
  before: unknown;
  after: unknown;
  reason: string;
  request_id: string;
  ip: string | null;
};
type Page = { next: string | null; results: AuditEvent[] };

/** "referral.stage_changed" -> "Referral stage changed". */
export function actionLabel(action: string): string {
  const text = action.replace(/[._]/g, ' ').trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** The cursor of the next page, from the API's ``next`` link. */
export function cursorOf(next: string | null): string | undefined {
  if (!next) return undefined;
  return new URL(next, 'http://x').searchParams.get('cursor') ?? undefined;
}

/** Local midnight of a yyyy-mm-dd day, plus ``days``, as an ISO time the API accepts. */
function dayStart(day: string, days = 0): string {
  const [y, m, d] = day.split('-').map(Number);
  return new Date(y, m - 1, d + days).toISOString();
}

function Details({ e }: { e: AuditEvent }) {
  const block = (label: string, value: unknown) =>
    value == null || (typeof value === 'object' && !Object.keys(value).length) ? null : (
      <div>
        <div className="text-xs font-medium text-muted-foreground">{label}</div>
        <pre className="mt-1 max-h-60 overflow-auto rounded-md bg-muted p-2 text-xs whitespace-pre-wrap break-all">
          {JSON.stringify(value, null, 2)}
        </pre>
      </div>
    );
  return (
    <div className="grid gap-3 md:grid-cols-2">
      {block('Before', e.before)}
      {block('After', e.after)}
      {e.reason && (
        <div className="md:col-span-2 text-sm">
          <span className="font-medium">Reason: </span>
          {e.reason}
        </div>
      )}
      <div className="md:col-span-2 text-xs text-muted-foreground">
        Event {e.id}
        {e.request_id && ` · request ${e.request_id}`}
        {e.ip && ` · from ${e.ip}`}
      </div>
    </div>
  );
}

export function AuditLogPage() {
  const [text, setText] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [filters, setFilters] = useState({ q: '', from: '', to: '' });
  const [open, setOpen] = useState<number | null>(null);

  const q = useInfiniteQuery({
    queryKey: ['audit-events', filters],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => {
      const p = new URLSearchParams();
      if (filters.q) p.set('q', filters.q);
      if (filters.from) p.set('from', dayStart(filters.from));
      if (filters.to) p.set('to', dayStart(filters.to, 1)); // the whole "to" day
      if (pageParam) p.set('cursor', pageParam);
      return api<Page>(`/audit/events?${p}`);
    },
    getNextPageParam: (last) => cursorOf(last.next),
  });
  const rows = q.data?.pages.flatMap((p) => p.results) ?? [];
  const filtered = Boolean(filters.q || filters.from || filters.to);

  return (
    <>
      <Helmet>
        <title>Audit log</title>
      </Helmet>
      <PageHeader
        crumbs={[
          { label: 'Administration', to: '/administration' },
          { label: 'Audit log' },
        ]}
        title="Audit log"
        description="Every significant change and decision, newest first: who did it, when, and what changed. Entries cannot be edited or deleted."
      />
      <form
        className="mb-4 flex flex-wrap items-end gap-3"
        onSubmit={(ev) => {
          ev.preventDefault();
          setOpen(null);
          setFilters({ q: text.trim(), from, to });
        }}
      >
        <div className="space-y-1.5">
          <Label htmlFor="audit-q">Search</Label>
          <Input
            id="audit-q"
            className="w-64"
            value={text}
            maxLength={100}
            placeholder="Action, person or record"
            onChange={(ev) => setText(ev.target.value)}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="audit-from">From</Label>
          <Input
            id="audit-from"
            type="date"
            value={from}
            max={to || undefined}
            onChange={(ev) => setFrom(ev.target.value)}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="audit-to">To</Label>
          <Input
            id="audit-to"
            type="date"
            value={to}
            min={from || undefined}
            onChange={(ev) => setTo(ev.target.value)}
          />
        </div>
        <Button type="submit">Show</Button>
        {filtered && (
          <Button
            type="button"
            variant="outline"
            onClick={() => {
              setText('');
              setFrom('');
              setTo('');
              setOpen(null);
              setFilters({ q: '', from: '', to: '' });
            }}
          >
            Clear
          </Button>
        )}
      </form>
      {q.isLoading ? (
        <LoadingState />
      ) : q.isError ? (
        <ErrorState error={q.error} onRetry={() => void q.refetch()} />
      ) : (
        <DataCard title="Events">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>When</TableHead>
                <TableHead>Who</TableHead>
                <TableHead>Action</TableHead>
                <TableHead>Record</TableHead>
                <TableHead />
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={5} className="text-muted-foreground">
                    {filtered
                      ? 'No events match. Try a wider date range or other words.'
                      : 'Nothing has been recorded yet.'}
                  </TableCell>
                </TableRow>
              )}
              {rows.map((e) => (
                <Fragment key={e.id}>
                  <TableRow>
                    <TableCell className="whitespace-nowrap">
                      {formatDateTime(e.at)}
                    </TableCell>
                    <TableCell>{e.actor_label || 'System'}</TableCell>
                    <TableCell>
                      {actionLabel(e.action)}
                      <div className="text-xs text-muted-foreground">
                        {e.action}
                      </div>
                    </TableCell>
                    <TableCell>
                      {e.object_type}
                      {e.object_id && (
                        <div className="max-w-48 truncate text-xs text-muted-foreground">
                          {e.object_id}
                        </div>
                      )}
                    </TableCell>
                    <TableCell className="text-end">
                      <Button
                        variant="outline"
                        size="sm"
                        aria-expanded={open === e.id}
                        aria-controls={`audit-details-${e.id}`}
                        onClick={() => setOpen(open === e.id ? null : e.id)}
                      >
                        {open === e.id ? 'Hide' : 'Details'}
                      </Button>
                    </TableCell>
                  </TableRow>
                  {open === e.id && (
                    <TableRow id={`audit-details-${e.id}`}>
                      <TableCell colSpan={5}>
                        <Details e={e} />
                      </TableCell>
                    </TableRow>
                  )}
                </Fragment>
              ))}
            </TableBody>
          </Table>
          {q.hasNextPage && (
            <div className="mt-4 flex justify-center">
              <Button
                variant="outline"
                disabled={q.isFetchingNextPage}
                onClick={() => void q.fetchNextPage()}
              >
                {q.isFetchingNextPage ? 'Loading…' : 'Load more'}
              </Button>
            </div>
          )}
        </DataCard>
      )}
    </>
  );
}
