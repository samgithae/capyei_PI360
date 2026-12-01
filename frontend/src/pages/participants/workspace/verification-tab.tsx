import { useState } from 'react';
import { useAuth } from '@/auth/auth-context';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BadgeCheck, FileQuestion, ShieldAlert } from 'lucide-react';
import { api, ApiError, post } from '@/lib/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Textarea } from '@/components/ui/textarea';
import { DataCard } from '@/components/data-card';
import { FormModal } from '@/components/shared/modals';
import { SelectField } from '@/components/shared/select-field';
import { EmptyState, ErrorState, LoadingState } from '@/components/states';
import { LEVELS } from '../capability-fields';
import { Field } from '../cv/cv-fields';
import type { CvProfileData, Fact, Opt } from '../cv/cv-types';
import { AssessmentCard } from './assessment-card';
import {
  entries,
  entryStatus,
  verificationCounts,
  type EntryStatus,
} from './readiness';
import { StatTile } from './stat-tile';
import { monthsText, shortDate } from './types';

const STATUS: Record<
  EntryStatus,
  {
    label: string;
    variant: 'success' | 'warning' | 'destructive' | 'secondary' | 'info';
  }
> = {
  verified: { label: 'Verified', variant: 'success' },
  pending: { label: 'Pending', variant: 'info' },
  rejected: { label: 'Rejected', variant: 'destructive' },
  needs_reassessment: { label: 'Needs reassessment', variant: 'warning' },
  unverified: { label: 'Not verified', variant: 'secondary' },
};
const SOURCE = { youth: 'Self-reported', import: 'Imported', staff: 'Staff' };

type Filter = EntryStatus | 'all';
/** Every count is also a filter: tap "Pending" to see only the entries waiting on evidence. */
const TILES: {
  key: Filter;
  label: string;
  tone?: 'success' | 'warning' | 'destructive' | 'info';
}[] = [
  { key: 'all', label: 'Total entries' },
  { key: 'verified', label: 'Verified', tone: 'success' },
  { key: 'pending', label: 'Pending', tone: 'info' },
  { key: 'unverified', label: 'Not yet checked' },
  {
    key: 'needs_reassessment',
    label: 'Changed since checked',
    tone: 'warning',
  },
  { key: 'rejected', label: 'Rejected', tone: 'destructive' },
];

interface Row {
  kind: string;
  fact: Fact;
  title: string;
  detail: string;
}

function rowsOf(p: CvProfileData): { heading: string; rows: Row[] }[] {
  const j = (...a: (string | number | null | undefined)[]) =>
    a.filter(Boolean).join(', ');
  return [
    {
      heading: 'Qualifications',
      rows: p.qualifications.map((x) => ({
        kind: 'qualification',
        fact: x,
        title: x.title || x.level,
        detail: j(x.level, x.institution, x.grade, x.year_awarded),
      })),
    },
    {
      heading: 'Skills',
      rows: p.skills.map((x) => ({
        kind: 'skill',
        fact: x,
        title: x.skill,
        detail: LEVELS.find((l) => l.id === String(x.proficiency))?.name ?? '',
      })),
    },
    {
      heading: 'Work experience',
      rows: p.experience.map((x) => ({
        kind: 'experience',
        fact: x,
        title: x.role_title,
        detail: j(x.employer_name, x.sector, monthsText(x.months)),
      })),
    },
    {
      heading: 'Certifications',
      rows: p.certifications.map((x) => ({
        kind: 'certification',
        fact: x,
        title: x.name,
        detail: j(x.issuer, x.year_obtained),
      })),
    },
    {
      heading: 'Practical experience',
      rows: p.practical.map((x) => ({
        kind: 'practical',
        fact: x,
        title: x.role || x.organisation,
        detail: j(x.organisation, x.kind),
      })),
    },
    {
      heading: 'Languages',
      rows: p.languages.map((x) => ({
        kind: 'language',
        fact: x,
        title: x.language,
        detail: x.proficiency,
      })),
    },
  ];
}

export type ReviewAction = 'verified' | 'pending' | 'rejected' | null;

const TITLES: Record<string, string> = {
  verified: 'Verify',
  pending: 'Request evidence',
  rejected: 'Reject',
};

function ReviewDialog({
  id,
  row,
  methods,
  statuses,
  action,
  onClose,
}: {
  id: string;
  row: Row;
  methods: Opt[];
  statuses: Opt[];
  /** Which button opened it; null is the general "Review again". */
  action: ReviewAction;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const v = row.fact.verification;
  const [status, setStatus] = useState<string>(
    action ?? v?.status ?? 'verified',
  );
  const [method, setMethod] = useState(v?.method ?? '');
  // A fresh request or rejection needs its own reason, not the old note.
  const [notes, setNotes] = useState(action ? '' : (v?.notes ?? ''));
  const [missing, setMissing] = useState('');
  const save = useMutation({
    mutationFn: () =>
      post(`/participants/${id}/verification`, {
        kind: row.kind,
        id: row.fact.id,
        status,
        method: status === 'verified' ? method : '',
        notes,
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['participant-profile', id] });
      void qc.invalidateQueries({ queryKey: ['participant-activity', id] });
      onClose();
    },
  });
  return (
    <FormModal
      open
      onOpenChange={(o) => !o && onClose()}
      title={`${(action && TITLES[action]) || 'Review'}: ${row.title}`}
      description={
        status === 'pending'
          ? 'Ask for the proof you need. The entry stays unverified until someone checks it.'
          : 'Record how this entry was checked. Only “Verified” counts as checked for matching.'
      }
      submitLabel={(action && TITLES[action]) || 'Save'}
      pending={save.isPending}
      error={
        missing ||
        (save.isError
          ? save.error instanceof ApiError
            ? save.error.message
            : 'Could not save. Try again.'
          : '')
      }
      onSubmit={() => {
        // The server insists on a method and a rejection reason; an evidence request needs to
        // say what is wanted, or nobody will know what to bring.
        const need =
          status === 'verified' && !method
            ? 'Choose how it was checked.'
            : status === 'pending' && !notes.trim()
              ? 'Say what evidence is needed.'
              : status === 'rejected' && !notes.trim()
                ? 'Say why it was rejected.'
                : '';
        setMissing(need);
        if (!need) save.mutate();
      }}
    >
      <div className="space-y-3">
        {!action && (
          <SelectField
            label="Outcome"
            value={status}
            options={statuses}
            onChange={setStatus}
          />
        )}
        {status === 'verified' && (
          <SelectField
            label="How was it checked?"
            value={method}
            options={methods}
            emptyLabel="Choose a method"
            onChange={setMethod}
          />
        )}
        <Field
          label={
            status === 'pending'
              ? 'What evidence is needed? (staff only)'
              : status === 'rejected'
                ? 'Why is it rejected? (staff only)'
                : 'Note (staff only)'
          }
          hint="Not shown on the CV or to employers. Tell the youth yourself if they need to act."
        >
          {(fid) => (
            <Textarea
              id={fid}
              rows={3}
              maxLength={1000}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          )}
        </Field>
      </div>
    </FormModal>
  );
}

/** One method and note applied to every ticked entry; rejection stays one entry at a time. */
function BulkBar({
  id,
  refs,
  methods,
  onDone,
}: {
  id: string;
  refs: { kind: string; id: string }[];
  methods: Opt[];
  onDone: () => void;
}) {
  const qc = useQueryClient();
  const [status, setStatus] = useState('verified');
  const [method, setMethod] = useState('');
  const [notes, setNotes] = useState('');
  const save = useMutation({
    mutationFn: () =>
      post(`/participants/${id}/verification/bulk`, {
        items: refs,
        status,
        method: status === 'verified' ? method : '',
        notes,
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['participant-profile', id] });
      void qc.invalidateQueries({ queryKey: ['participant-activity', id] });
      onDone();
    },
  });
  const needsMethod = status === 'verified' && !method;
  return (
    <section
      aria-label="Bulk verification"
      className="sticky bottom-2 z-10 space-y-3 rounded-lg border bg-background p-4 shadow-md"
    >
      <p className="text-sm font-medium">
        {refs.length} {refs.length === 1 ? 'entry' : 'entries'} selected
      </p>
      <div className="grid gap-3 sm:grid-cols-2">
        <SelectField
          label="Outcome for all selected"
          value={status}
          options={[
            { id: 'verified', name: 'Verified' },
            { id: 'needs_reassessment', name: 'Needs reassessment' },
          ]}
          onChange={setStatus}
        />
        {status === 'verified' && (
          <SelectField
            label="How were they checked?"
            value={method}
            options={methods}
            emptyLabel="Choose a method"
            onChange={setMethod}
          />
        )}
      </div>
      <Field
        label="Note for all selected (staff only)"
        hint="To reject an entry, use its own Review button so the reason is recorded against it."
      >
        {(fid) => (
          <Textarea
            id={fid}
            rows={2}
            maxLength={1000}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        )}
      </Field>
      {save.isError && (
        <p role="alert" className="text-sm text-destructive">
          {save.error instanceof ApiError
            ? save.error.message
            : 'Could not save. Try again.'}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button
          size="md"
          disabled={save.isPending || needsMethod}
          onClick={() => save.mutate()}
        >
          Apply to {refs.length} selected
        </Button>
        <Button size="md" variant="outline" onClick={onDone}>
          Clear selection
        </Button>
      </div>
    </section>
  );
}

/** Every entry on the CV with who recorded it and where it stands with staff checks. */
export function VerificationTab({ id }: { id: string }) {
  const { can } = useAuth();
  const [reviewing, setReviewing] = useState<{
    row: Row;
    action: ReviewAction;
  } | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [filter, setFilter] = useState<Filter>('all');
  const open = (row: Row, action: ReviewAction) =>
    setReviewing({ row, action });
  const q = useQuery({
    queryKey: ['participant-profile', id],
    queryFn: () => api<CvProfileData>(`/participants/${id}/profile`),
    retry: false,
  });
  if (q.isError)
    return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  if (!q.data) return <LoadingState />;
  const p = q.data;
  const canEdit = can('participants.edit');
  const counts = verificationCounts(p);
  const groups = rowsOf(p).filter((g) => g.rows.length > 0);
  const shown = groups
    .map((g) => ({
      ...g,
      rows: g.rows.filter(
        (r) => filter === 'all' || entryStatus(r.fact) === filter,
      ),
    }))
    .filter((g) => g.rows.length > 0);
  const checkable = groups.flatMap((g) => g.rows).filter((r) => r.fact.id);
  const refs = checkable
    .filter((r) => picked.includes(r.fact.id as string))
    .map((r) => ({ kind: r.kind, id: r.fact.id as string }));
  const toggle = (rid: string, on: boolean) =>
    setPicked((cur) =>
      on
        ? [...cur.filter((x) => x !== rid), rid]
        : cur.filter((x) => x !== rid),
    );
  if (entries(p).length === 0)
    return (
      <EmptyState
        title="Nothing to verify yet"
        hint="Add skills, education or experience on the CV tab first. Until then the system shows this youth as “not enough information”."
      />
    );
  return (
    <div className="space-y-5">
      <section
        aria-label="Verification summary"
        className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6"
      >
        {TILES.map((t) => (
          <StatTile
            key={t.key}
            label={t.label}
            value={t.key === 'all' ? counts.total : counts[t.key]}
            tone={t.tone}
            active={filter === t.key}
            onClick={() => setFilter(filter === t.key ? 'all' : t.key)}
          />
        ))}
      </section>
      {filter !== 'all' && (
        <p className="text-sm text-muted-foreground">
          Showing {STATUS[filter].label.toLowerCase()} entries only.{' '}
          <Button
            variant="ghost"
            size="sm"
            className="h-auto p-0 align-baseline text-primary"
            onClick={() => setFilter('all')}
          >
            Show all
          </Button>
        </p>
      )}
      {shown.length === 0 && (
        <EmptyState
          title="No entries with this status"
          hint="Pick another count above, or show all."
        />
      )}

      {canEdit && checkable.length > 1 && (
        <label className="flex items-center gap-2 text-sm">
          <Checkbox
            aria-label="Select all entries"
            checked={picked.length === checkable.length}
            onCheckedChange={(v) =>
              setPicked(
                v === true ? checkable.map((r) => r.fact.id as string) : [],
              )
            }
          />
          Select all entries to check them together
        </label>
      )}
      {shown.map((g) => (
        <DataCard key={g.heading} title={g.heading}>
          <ul className="divide-y divide-border text-sm">
            {g.rows.map((r) => {
              const st = entryStatus(r.fact);
              const v = r.fact.verification;
              return (
                <li
                  key={r.fact.id}
                  className="flex flex-wrap items-start justify-between gap-3 p-4"
                >
                  {canEdit && r.fact.id && (
                    <Checkbox
                      aria-label={`Select ${r.title}`}
                      className="mt-1"
                      checked={picked.includes(r.fact.id)}
                      onCheckedChange={(v) =>
                        toggle(r.fact.id as string, v === true)
                      }
                    />
                  )}
                  <div className="min-w-0 flex-1 space-y-1">
                    <p className="font-medium break-words">{r.title}</p>
                    {r.detail && (
                      <p className="break-words text-muted-foreground">
                        {r.detail}
                      </p>
                    )}
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge
                        variant={STATUS[st].variant}
                        appearance="light"
                        size="sm"
                      >
                        {STATUS[st].label}
                      </Badge>
                      {r.fact.source && (
                        <span className="text-xs text-muted-foreground">
                          {SOURCE[r.fact.source]}
                        </span>
                      )}
                      {(v?.decided_by || r.fact.verified_by) && (
                        <span className="text-xs text-muted-foreground">
                          by {v?.decided_by || r.fact.verified_by}
                          {shortDate(v?.decided_at ?? r.fact.verified_at)
                            ? ` on ${shortDate(v?.decided_at ?? r.fact.verified_at)}`
                            : ''}
                        </span>
                      )}
                      {v?.method && (
                        <span className="text-xs text-muted-foreground">
                          Method:{' '}
                          {p.options.verification_methods.find(
                            (m) => m.id === v.method,
                          )?.name ?? v.method}
                        </span>
                      )}
                    </div>
                    {v?.notes && (
                      <p className="text-xs break-words text-muted-foreground">
                        {st === 'pending'
                          ? 'Evidence requested'
                          : st === 'rejected'
                            ? 'Reason'
                            : 'Note'}
                        : {v.notes}
                      </p>
                    )}
                  </div>
                  {canEdit && r.fact.id && (
                    <div className="flex flex-wrap gap-1">
                      {st === 'verified' ? (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => open(r, null)}
                        >
                          Review again
                        </Button>
                      ) : (
                        <>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => open(r, 'verified')}
                          >
                            <BadgeCheck /> Verify
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => open(r, 'pending')}
                          >
                            <FileQuestion /> Request evidence
                          </Button>
                          {st !== 'rejected' && (
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => open(r, 'rejected')}
                            >
                              <ShieldAlert /> Reject
                            </Button>
                          )}
                        </>
                      )}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </DataCard>
      ))}
      {canEdit && refs.length > 0 && (
        <BulkBar
          id={id}
          refs={refs}
          methods={p.options.verification_methods}
          onDone={() => setPicked([])}
        />
      )}
      {reviewing && (
        <ReviewDialog
          key={`${reviewing.row.fact.id}-${reviewing.action}`}
          id={id}
          row={reviewing.row}
          action={reviewing.action}
          methods={p.options.verification_methods}
          statuses={p.options.verification_statuses}
          onClose={() => setReviewing(null)}
        />
      )}

      {/* The trainer's competency scores sit beside the skills they speak to. */}
      <AssessmentCard participantId={id} />
    </div>
  );
}
