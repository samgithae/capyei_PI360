import { useState } from 'react';
import { useAuth } from '@/auth/auth-context';
import { CvDocument } from '@/pages/participants/cv/cv-document';
import type { CvDoc } from '@/pages/participants/cv/cv-types';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Helmet } from 'react-helmet-async';
import { api, ApiError, post } from '@/lib/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Textarea } from '@/components/ui/textarea';
import { DataCard, FilterSelect, SearchBox } from '@/components/data-card';
import { SummaryStatCard } from '@/components/shared/info-card';
import { PageHeader } from '@/components/shared/page-header';
import { EmptyState, ErrorState, LoadingState } from '@/components/states';

export interface Registration {
  id: string;
  name: string;
  date_of_birth: string;
  email: string;
  phone: string;
  programme_code: string;
  enrollment_no: string;
  email_verified: boolean;
  phone_verified: boolean;
  status: string;
  status_label: string;
  possible_duplicate: boolean;
  reviewed_by: string;
  decision_reason: string;
  created_at: string;
  /** The youth already has an account and a draft record they are filling in. */
  has_draft?: boolean;
  submitted_at?: string | null;
}
export interface RegistrationQueue {
  total: number;
  counts: Record<string, number>;
  results: Registration[];
}

const FILTERS = [
  ['', 'All'],
  ['pending_verification', 'Waiting for e-mail confirmation'],
  ['verified', 'Completing profile'],
  ['under_review', 'Profile submitted'],
  ['rejected', 'Rejected'],
  ['expired', 'Expired'],
] as const;

const errorText = (e: unknown) =>
  e instanceof ApiError ? e.message : 'Something went wrong.';

interface Match {
  id: string;
  name: string;
  status: string;
  county: string;
  projects: string[];
  reasons: { code: string; text: string }[];
}

interface DecisionResult {
  invite?: { sent: boolean; reason: string; message?: string };
}

const INVITE_NOTE: Record<string, string> = {
  already_signed_in:
    'Confirmed. The youth already signs in, so they were sent a "registration confirmed" e-mail.',
  already_has_account:
    'This youth already has an account, so no new invitation was sent.',
  mail_failed:
    'Saved, but the invitation e-mail could not be sent. Send it from the youth’s page.',
  refused:
    'Saved, but the invitation could not be sent. Send it from the youth’s page.',
  unverified_email: 'No invitation sent: the e-mail was not confirmed.',
  record_unavailable: 'No invitation sent: the youth record is not available.',
};

/** Approving a sign-up (NEW-046): who on file looks like this person, then link to them or
 * approve as a new youth. Both need a reason; a new youth when someone similar exists also needs
 * a tick to say you looked. */
interface Offer {
  id: string;
  project: string;
  label: string;
}

/** Optional: which project course to place the approved youth in. */
function OfferPicker({
  value,
  onChange,
}: {
  value: string;
  onChange: (v: string) => void;
}) {
  const offers = useQuery({
    queryKey: ['registrations', 'offers'],
    queryFn: () => api<Offer[]>('/registrations/offers'),
  });
  return (
    <label className="block space-y-1 text-sm">
      <span className="font-medium">Project (optional)</span>
      <select
        aria-label="Project course"
        className="w-full rounded-md border bg-background px-3 py-2 text-sm"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">Do not assign a project now</option>
        {(Array.isArray(offers.data) ? offers.data : []).map((o) => (
          <option key={o.id} value={o.id}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

function ApprovePanel({
  r,
  onDone,
}: {
  r: Registration;
  onDone: (res: DecisionResult) => void;
}) {
  const { can } = useAuth();
  const [reason, setReason] = useState('');
  const [confirm, setConfirm] = useState(false);
  const [offer, setOffer] = useState('');
  const [error, setError] = useState('');
  const matches = useQuery({
    queryKey: ['registrations', r.id, 'matches'],
    queryFn: () => api<{ matches: Match[] }>(`/registrations/${r.id}/matches`),
    retry: false,
  });
  const found = matches.data?.matches ?? [];
  const decide = useMutation({
    mutationFn: (v: { path: string; body: object }) =>
      post<DecisionResult>(`/registrations/${r.id}/${v.path}`, v.body),
    onSuccess: onDone,
    onError: (e) => setError(errorText(e)),
  });
  const go = (path: string, body: object) => {
    setError('');
    decide.mutate({ path, body: { reason, ...body } });
  };
  return (
    <div className="space-y-3">
      <h3 className="text-sm font-semibold">Who is already on file?</h3>
      {matches.isLoading && <LoadingState />}
      {matches.isSuccess && found.length === 0 && (
        <p className="text-sm">No one similar was found.</p>
      )}
      {found.map((m) => (
        <div
          key={m.id}
          className="flex items-center justify-between gap-2 rounded border p-2 text-sm"
        >
          <div>
            <span className="font-medium">{m.name}</span>
            {m.county && ` · ${m.county}`}
            {m.projects.length > 0 && ` · ${m.projects.join(', ')}`}
            <p className="text-xs text-muted-foreground">
              {m.reasons.map((x) => x.text).join('; ')}
            </p>
          </div>
          <Button
            size="sm"
            variant="outline"
            disabled={decide.isPending}
            aria-label={`Link to ${m.name}`}
            onClick={() => go('link', { participant_id: m.id })}
          >
            Link to this person
          </Button>
        </div>
      ))}
      <Textarea
        aria-label={`Reason for deciding ${r.name}`}
        placeholder="Why this decision? (required)"
        value={reason}
        onChange={(e) => setReason(e.target.value)}
      />
      {found.length > 0 && (
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={confirm}
            onChange={(e) => setConfirm(e.target.checked)}
          />
          I have looked, and this is a different person.
        </label>
      )}
      {can('participants.edit') && (
        <OfferPicker value={offer} onChange={setOffer} />
      )}
      {can('participants.edit') && (
        <Button
          size="sm"
          disabled={decide.isPending}
          onClick={() =>
            go('create', {
              confirm_similar: confirm,
              ...(offer && { cohort_course_id: offer }),
            })
          }
        >
          {r.has_draft
            ? 'Approve as a new youth'
            : 'Approve and create a record'}
        </Button>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}

const DECIDABLE = ['verified', 'under_review'];
const isOpen = (r: Registration) =>
  !['approved_new', 'linked_existing', 'rejected', 'expired'].includes(
    r.status,
  );
const STATUS_LABEL: Record<string, string> = Object.fromEntries(
  FILTERS.filter(([v]) => v),
);

interface Profile {
  registration: Registration;
  cv: CvDoc | null;
}

/** "View": the sign-up and, when the youth already signed in, the profile/CV they filled in.
 * Approve and Reject from here close the dialog and open the same step in the row. */
function ViewDialog({
  r,
  open,
  onOpenChange,
  onApprove,
  onReject,
}: {
  r: Registration;
  open: boolean;
  onOpenChange: (v: boolean) => void;
  onApprove?: () => void;
  onReject?: () => void;
}) {
  const profile = useQuery({
    queryKey: ['registrations', r.id, 'profile'],
    queryFn: () => api<Profile>(`/registrations/${r.id}/profile`),
    enabled: open,
    retry: false,
  });
  const details: [string, string][] = [
    ['Date of birth', r.date_of_birth],
    [
      'E-mail',
      r.email
        ? `${r.email}${r.email_verified ? ' (confirmed)' : ' (not confirmed)'}`
        : '',
    ],
    ['Phone', r.phone],
    [
      'Project / number',
      [r.programme_code, r.enrollment_no].filter(Boolean).join(' / '),
    ],
    ['Status', STATUS_LABEL[r.status] ?? r.status_label],
    ['Signed up', new Date(r.created_at).toLocaleDateString()],
  ];
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-4xl">
        <DialogHeader>
          <DialogTitle>{r.name}</DialogTitle>
          <DialogDescription>
            What the youth gave when they signed up, and the profile they have
            filled in so far.
          </DialogDescription>
        </DialogHeader>
        <DialogBody className="max-h-[70vh] space-y-4 overflow-y-auto text-sm">
          <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr]">
            {details
              .filter(([, v]) => v)
              .map(([k, v]) => (
                <div key={k} className="contents">
                  <dt className="text-muted-foreground">{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
          </dl>
          {profile.isLoading && <LoadingState />}
          {profile.isError && (
            <p role="alert" className="text-destructive">
              {errorText(profile.error)}
            </p>
          )}
          {profile.isSuccess &&
            (profile.data.cv ? (
              <CvDocument cv={profile.data.cv} />
            ) : (
              <p className="text-muted-foreground">
                No profile yet: the youth has not confirmed their e-mail and
                signed in.
              </p>
            ))}
        </DialogBody>
        {(onApprove || onReject) && (
          <DialogFooter>
            {onReject && (
              <Button variant="outline" onClick={onReject}>
                Reject
              </Button>
            )}
            {onApprove && <Button onClick={onApprove}>Approve</Button>}
          </DialogFooter>
        )}
      </DialogContent>
    </Dialog>
  );
}

function Row({
  r,
  selected,
  onSelect,
}: {
  r: Registration;
  selected: boolean;
  onSelect: (v: boolean) => void;
}) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [panel, setPanel] = useState<'approve' | 'reject' | null>(null);
  const [viewing, setViewing] = useState(false);
  const [inviteNote, setInviteNote] = useState('');
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');
  const done = () => qc.invalidateQueries({ queryKey: ['registrations'] });
  const reject = useMutation({
    mutationFn: () => post(`/registrations/${r.id}/reject`, { reason }),
    onSuccess: () => {
      setPanel(null);
      setReason('');
      done();
    },
    onError: (e) => setError(errorText(e)),
  });
  const remove = useMutation({
    mutationFn: () => api(`/registrations/${r.id}`, { method: 'DELETE' }),
    onSuccess: done,
    onError: (e) => setError(errorText(e)),
  });
  const settled = r.status === 'approved_new' || r.status === 'linked_existing';
  const deletable = r.status === 'rejected' || r.status === 'expired';
  const canApprove = DECIDABLE.includes(r.status);
  const canReject = isOpen(r);
  const show = (p: 'approve' | 'reject') => {
    setViewing(false);
    setError('');
    setPanel(p);
  };
  return (
    <>
      <TableRow data-state={selected ? 'selected' : undefined}>
        <TableCell className="w-8">
          {canReject && (
            <Checkbox
              aria-label={`Select ${r.name}`}
              checked={selected}
              onCheckedChange={(v) => onSelect(v === true)}
            />
          )}
        </TableCell>
        <TableCell className="font-medium">
          <button
            type="button"
            className="text-left text-primary hover:underline"
            onClick={() => setViewing(true)}
          >
            {r.name}
          </button>
        </TableCell>
        <TableCell>{r.date_of_birth}</TableCell>
        <TableCell>
          {r.email}
          {r.email && !r.email_verified && ' (not verified)'}
          {r.email && r.phone && <br />}
          {r.phone}
          {r.phone && !r.phone_verified && ' (not verified)'}
        </TableCell>
        <TableCell>
          {[r.programme_code, r.enrollment_no].filter(Boolean).join(' / ')}
        </TableCell>
        <TableCell>
          <Badge variant="outline">
            {STATUS_LABEL[r.status] ?? r.status_label}
          </Badge>
          {r.possible_duplicate && (
            <Badge className="ml-1">Possible duplicate</Badge>
          )}
          {r.has_draft && !settled && (
            <p className="text-xs text-muted-foreground">
              {r.submitted_at
                ? `Profile submitted ${new Date(r.submitted_at).toLocaleDateString()}`
                : 'Signed in, still completing their profile'}
            </p>
          )}
          {r.decision_reason && (
            <p className="text-xs text-muted-foreground">{r.decision_reason}</p>
          )}
          {inviteNote && (
            <p className="text-xs" role="status">
              {inviteNote}
            </p>
          )}
        </TableCell>
        <TableCell className="space-x-2 text-right whitespace-nowrap">
          <Button size="sm" variant="outline" onClick={() => setViewing(true)}>
            View
          </Button>
          {canApprove && (
            <Button
              size="sm"
              onClick={() =>
                panel === 'approve' ? setPanel(null) : show('approve')
              }
            >
              Approve
            </Button>
          )}
          {canReject && (
            <Button size="sm" variant="outline" onClick={() => show('reject')}>
              Reject
            </Button>
          )}
          {deletable && can('config.manage') && (
            <Button
              size="sm"
              variant="outline"
              disabled={remove.isPending}
              onClick={() => remove.mutate()}
            >
              Delete
            </Button>
          )}
        </TableCell>
      </TableRow>
      <ViewDialog
        r={r}
        open={viewing}
        onOpenChange={setViewing}
        onApprove={canApprove ? () => show('approve') : undefined}
        onReject={canReject ? () => show('reject') : undefined}
      />
      {panel === 'approve' && (
        <TableRow>
          <TableCell colSpan={7}>
            <ApprovePanel
              r={r}
              onDone={(res) => {
                setPanel(null);
                setInviteNote(
                  res.invite?.sent
                    ? 'Invitation sent to the e-mail address they confirmed.'
                    : (INVITE_NOTE[res.invite?.reason ?? ''] ?? ''),
                );
                done();
              }}
            />
          </TableCell>
        </TableRow>
      )}
      {(panel === 'reject' || error) && (
        <TableRow>
          <TableCell colSpan={7} className="space-y-2">
            {panel === 'reject' && (
              <>
                <Textarea
                  aria-label={`Reason for rejecting ${r.name}`}
                  placeholder="Why is this request being rejected?"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    disabled={reject.isPending}
                    onClick={() => {
                      setError('');
                      reject.mutate();
                    }}
                  >
                    Confirm rejection
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setPanel(null)}
                  >
                    Cancel
                  </Button>
                </div>
              </>
            )}
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
          </TableCell>
        </TableRow>
      )}
    </>
  );
}

interface BulkResult {
  id: string;
  name: string;
  ok: boolean;
  message: string;
}

/** Approve or reject the ticked sign-ups in one go, with one reason. The server decides each on
 * its own: one with similar people on file (or not ready) is skipped and listed, so it can be
 * opened and decided by hand. */
function BulkBar({ ids, onClear }: { ids: string[]; onClear: () => void }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [reason, setReason] = useState('');
  const [results, setResults] = useState<BulkResult[]>([]);
  const [offer, setOffer] = useState('');
  const [error, setError] = useState('');
  const run = useMutation({
    mutationFn: (action: 'approve' | 'reject') =>
      post<{ done: number; failed: number; results: BulkResult[] }>(
        '/registrations/bulk',
        {
          action,
          ids,
          reason,
          ...(action === 'approve' && offer && { cohort_course_id: offer }),
        },
      ),
    onSuccess: (res) => {
      setResults(res.results);
      setReason('');
      onClear();
      void qc.invalidateQueries({ queryKey: ['registrations'] });
    },
    onError: (e) => setError(errorText(e)),
  });
  const go = (action: 'approve' | 'reject') => {
    setError('');
    setResults([]);
    run.mutate(action);
  };
  if (ids.length === 0 && results.length === 0) return null;
  return (
    <section
      aria-label="Bulk actions"
      className="space-y-2 rounded-lg border bg-muted/30 p-3"
    >
      {ids.length > 0 && (
        <>
          <p className="text-sm font-medium">{ids.length} selected</p>
          <Textarea
            aria-label="Reason for the selected"
            placeholder="Reason for this decision (required, saved on each)"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
          {can('participants.edit') && (
            <OfferPicker value={offer} onChange={setOffer} />
          )}
          <div className="flex flex-wrap gap-2">
            {can('participants.edit') && (
              <Button
                size="sm"
                disabled={run.isPending || !reason.trim()}
                onClick={() => go('approve')}
              >
                Approve selected
              </Button>
            )}
            <Button
              size="sm"
              variant="outline"
              disabled={run.isPending || !reason.trim()}
              onClick={() => go('reject')}
            >
              Reject selected
            </Button>
            <Button size="sm" variant="ghost" onClick={onClear}>
              Clear selection
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">
            Approving makes each a new youth, placed in the project you choose.
            Anyone with similar people on file is skipped: open them with View
            and decide one by one.
          </p>
        </>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      {results.length > 0 && (
        <div role="status" className="space-y-1 text-sm">
          <p className="font-medium">
            {results.filter((x) => x.ok).length} done,{' '}
            {results.filter((x) => !x.ok).length} skipped
          </p>
          <ul className="list-disc pl-5">
            {results.map((x) => (
              <li key={x.id} className={x.ok ? '' : 'text-destructive'}>
                {x.name || x.id}: {x.message}
              </li>
            ))}
          </ul>
          <Button size="sm" variant="ghost" onClick={() => setResults([])}>
            Dismiss
          </Button>
        </div>
      )}
    </section>
  );
}

export function RegistrationsPage() {
  const [status, setStatus] = useState('');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<string[]>([]);
  const query = useQuery({
    queryKey: ['registrations', status, search],
    queryFn: () =>
      api<RegistrationQueue>(
        `/registrations?status=${encodeURIComponent(status)}&search=${encodeURIComponent(search)}`,
      ),
    retry: false,
  });
  // Headline counts are over every request, whatever the filter or search below says.
  const tally = (statuses: string[]) =>
    query.data
      ? statuses.reduce((n, k) => n + (query.data.counts[k] ?? 0), 0)
      : undefined;
  const off = query.error instanceof ApiError && query.error.status === 404;
  const rows = query.data?.results ?? [];
  const selectable = rows.filter(isOpen).map((r) => r.id);
  // Only ticks for rows still on screen count (a filter or search may hide some).
  const ticked = selected.filter((id) => selectable.includes(id));
  const allTicked =
    selectable.length > 0 && ticked.length === selectable.length;
  const toggle = (id: string, on: boolean) =>
    setSelected((s) => (on ? [...s, id] : s.filter((x) => x !== id)));
  return (
    <div className="container-fluid space-y-5">
      <Helmet>
        <title>Self-registrations</title>
      </Helmet>
      <PageHeader
        crumbs={[{ label: 'Participants' }, { label: 'Self-registrations' }]}
        title="Self-registrations"
        description="Youth who signed themselves up. Nothing here is a youth record until it is approved or linked to one."
      />
      {off ? (
        <EmptyState
          title="Self-registration is switched off"
          hint="An administrator can turn on the portal.self_registration feature flag when CAP-YEI has approved the consent wording."
        />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <SummaryStatCard
              label="Awaiting decision"
              value={tally(['under_review'])}
            />
            <SummaryStatCard
              label="Still signing up"
              value={tally(['pending_verification', 'verified'])}
            />
            <SummaryStatCard
              label="Approved"
              value={tally(['approved_new', 'linked_existing'])}
            />
            <SummaryStatCard
              label="Rejected or expired"
              value={tally(['rejected', 'expired'])}
            />
          </div>
          <BulkBar ids={ticked} onClear={() => setSelected([])} />
          <DataCard
            toolbar={
              <>
                <SearchBox
                  placeholder="Search name, e-mail or phone"
                  defaultValue={search}
                  onSubmit={setSearch}
                />
                <FilterSelect
                  label="All statuses"
                  value={status}
                  options={FILTERS.filter(([v]) => v).map(([id, name]) => ({
                    id,
                    name: `${name} (${query.data?.counts[id] ?? 0})`,
                  }))}
                  onChange={setStatus}
                  className="w-64"
                />
              </>
            }
            footer={
              query.data ? (
                <span className="text-sm text-muted-foreground">
                  {query.data.total} registration
                  {query.data.total === 1 ? '' : 's'}
                </span>
              ) : undefined
            }
          >
            {query.isLoading ? (
              <LoadingState />
            ) : query.isError ? (
              <ErrorState error={query.error} onRetry={() => query.refetch()} />
            ) : rows.length === 0 ? (
              <div className="p-5">
                <EmptyState title="No self-registrations" />
              </div>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-8">
                      {selectable.length > 0 && (
                        <Checkbox
                          aria-label="Select all"
                          checked={allTicked}
                          onCheckedChange={(v) =>
                            setSelected(v === true ? selectable : [])
                          }
                        />
                      )}
                    </TableHead>
                    <TableHead>Name</TableHead>
                    <TableHead>Date of birth</TableHead>
                    <TableHead>Contact</TableHead>
                    <TableHead>Project / number</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {query.data!.results.map((r) => (
                    <Row
                      key={r.id}
                      r={r}
                      selected={ticked.includes(r.id)}
                      onSelect={(on) => toggle(r.id, on)}
                    />
                  ))}
                </TableBody>
              </Table>
            )}
          </DataCard>
        </>
      )}
    </div>
  );
}
