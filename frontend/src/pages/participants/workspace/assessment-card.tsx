import { useState } from 'react';
import { useAuth } from '@/auth/auth-context';
import { errorText } from '@/pages/cases/case-shared';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '@/lib/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

interface CategoryResult {
  code: string;
  label: string;
  mean: number | null;
  answered: number;
  of: number;
}
interface Result {
  categories: CategoryResult[];
  total: number | null;
  answered: number;
  of: number;
}
export interface AssessmentRow {
  id: string;
  status: 'draft' | 'submitted' | 'superseded';
  round: number | null;
  assessed_on: string;
  assessor: string;
  comment: string;
  reason: string;
  scores: Record<string, number>;
  result: Result;
}
interface Instrument {
  code: string;
  label: string;
  criteria: { code: string; label: string }[];
}
interface Body {
  instrument: Instrument[];
  scale: [number, number];
  draft: AssessmentRow | null;
  history: AssessmentRow[];
}

export const totalText = (r: Result) =>
  r.total === null
    ? 'No score yet'
    : `${r.total.toFixed(1)} of 5 (${r.answered} of ${r.of} criteria completed)`;

/** Trainer competency assessment (D-074 to D-076). Shown to people who may view assessments;
 * only Administrators and Placement officers record them. */
export function AssessmentCard({ participantId }: { participantId: string }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const key = ['assessments', participantId];
  const base = `/participants/${participantId}/assessments`;
  const q = useQuery({
    queryKey: key,
    queryFn: () => api<Body>(base),
    enabled: can('ydm.view'),
  });
  const [mode, setMode] = useState<'new' | 'correct' | null>(null);
  const [target, setTarget] = useState<AssessmentRow | null>(null);
  const [scores, setScores] = useState<Record<string, number>>({});
  const [on, setOn] = useState('');
  const [comment, setComment] = useState('');
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');

  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const payload = () => ({ scores, assessed_on: on || undefined, comment });
  const fail = (e: unknown) => setError(errorText(e));
  const draft = useMutation({
    mutationFn: () =>
      api<AssessmentRow>(`${base}/draft`, {
        method: 'PUT',
        body: JSON.stringify(payload()),
      }),
    onSuccess: () => {
      refresh();
      setMode(null);
    },
    onError: fail,
  });
  const submit = useMutation({
    mutationFn: async () => {
      await api(`${base}/draft`, {
        method: 'PUT',
        body: JSON.stringify(payload()),
      });
      return api<AssessmentRow>(`${base}/submit`, { method: 'POST' });
    },
    onSuccess: () => {
      refresh();
      qc.invalidateQueries({ queryKey: ['opportunity-suggestions'] });
      setMode(null);
    },
    onError: fail,
  });
  const correct = useMutation({
    mutationFn: () =>
      api<AssessmentRow>(`/assessments/${target?.id}/correct`, {
        method: 'POST',
        body: JSON.stringify({ ...payload(), reason: reason.trim() }),
      }),
    onSuccess: () => {
      refresh();
      qc.invalidateQueries({ queryKey: ['opportunity-suggestions'] });
      setMode(null);
    },
    onError: fail,
  });

  const d = q.data;
  if (!can('ydm.view') || !d) return null;
  const current = d.history.find((h) => h.status === 'submitted');
  const pending = draft.isPending || submit.isPending || correct.isPending;
  const open = (m: 'new' | 'correct', from: AssessmentRow | null) => {
    setMode(m);
    setTarget(m === 'correct' ? from : null);
    setScores(from?.scores ?? {});
    setOn(from?.assessed_on ?? new Date().toISOString().slice(0, 10));
    setComment(from?.comment ?? '');
    setReason('');
    setError('');
  };
  const set = (code: string, v: string) =>
    setScores((s) => {
      const next = { ...s };
      if (v === '') delete next[code];
      else next[code] = Number(v);
      return next;
    });

  return (
    <Card>
      <CardHeader>
        <CardTitle>Trainer competency assessment</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        {current ? (
          <div className="space-y-2">
            <p>
              Round {current.round}, {current.assessed_on}
              {current.assessor ? `, by ${current.assessor}` : ''}:{' '}
              <strong>{totalText(current.result)}</strong>
            </p>
            <ul className="grid gap-1 sm:grid-cols-2">
              {current.result.categories.map((c) => (
                <li key={c.code}>
                  {c.label}:{' '}
                  {c.mean === null
                    ? 'not assessed'
                    : `${c.mean.toFixed(1)} (${c.answered} of ${c.of})`}
                </li>
              ))}
            </ul>
            {current.comment && <p>Comment: {current.comment}</p>}
          </div>
        ) : (
          <p className="text-muted-foreground">
            No assessment yet. A youth with no assessment is never counted
            against in matching.
          </p>
        )}
        {d.draft && (
          <p>
            <Badge variant="secondary">Draft</Badge> A draft from{' '}
            {d.draft.assessed_on} is waiting to be submitted.
          </p>
        )}
        {can('ydm.assess') && (
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              onClick={() => open('new', d.draft ?? current ?? null)}
            >
              {d.draft ? 'Continue draft' : 'Record assessment'}
            </Button>
            {current && (
              <Button
                variant="outline"
                onClick={() => open('correct', current)}
              >
                Correct this assessment
              </Button>
            )}
          </div>
        )}
        {d.history.length > 0 && (
          <div>
            <h4 className="mb-1 font-medium">History</h4>
            <ul className="space-y-1">
              {d.history.map((h) => (
                <li key={h.id}>
                  Round {h.round}, {h.assessed_on}: {totalText(h.result)}
                  {h.status === 'superseded' && ' (replaced by a correction)'}
                  {h.reason && ` Reason: ${h.reason}`}
                </li>
              ))}
            </ul>
          </div>
        )}
        <Dialog open={mode !== null} onOpenChange={(o) => !o && setMode(null)}>
          <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
            <DialogHeader>
              <DialogTitle>
                {mode === 'correct'
                  ? 'Correct the assessment'
                  : 'Record an assessment'}
              </DialogTitle>
              <DialogDescription>
                Score each criterion from 1 to 5, or leave it blank if it was
                not assessed. A blank is never counted as zero.
                {mode === 'correct'
                  ? ' The earlier assessment is kept in the history.'
                  : ''}
              </DialogDescription>
            </DialogHeader>
            <DialogBody className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="assessed-on">Assessed on</Label>
                <Input
                  id="assessed-on"
                  type="date"
                  max={new Date().toISOString().slice(0, 10)}
                  value={on}
                  onChange={(e) => setOn(e.target.value)}
                />
              </div>
              {d.instrument.map((c) => (
                <fieldset key={c.code} className="space-y-2">
                  <legend className="font-medium">{c.label}</legend>
                  {c.criteria.map((k) => (
                    <div
                      key={k.code}
                      className="flex items-center justify-between gap-3"
                    >
                      <Label htmlFor={`crit-${k.code}`}>{k.label}</Label>
                      <select
                        id={`crit-${k.code}`}
                        className="h-9 w-24 rounded-md border bg-background px-2"
                        value={scores[k.code] ?? ''}
                        onChange={(e) => set(k.code, e.target.value)}
                      >
                        <option value="">Blank</option>
                        {[1, 2, 3, 4, 5].map((n) => (
                          <option key={n} value={n}>
                            {n}
                          </option>
                        ))}
                      </select>
                    </div>
                  ))}
                </fieldset>
              ))}
              <div className="space-y-1.5">
                <Label htmlFor="assessment-comment">
                  Comment (staff only, the youth never sees it)
                </Label>
                <Input
                  id="assessment-comment"
                  value={comment}
                  maxLength={2000}
                  onChange={(e) => setComment(e.target.value)}
                />
              </div>
              {mode === 'correct' && (
                <div className="space-y-1.5">
                  <Label htmlFor="assessment-reason">
                    Reason for correcting
                  </Label>
                  <Input
                    id="assessment-reason"
                    value={reason}
                    maxLength={300}
                    onChange={(e) => setReason(e.target.value)}
                  />
                </div>
              )}
              {error && (
                <p role="alert" className="text-destructive">
                  {error}
                </p>
              )}
            </DialogBody>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setMode(null)}
              >
                Cancel
              </Button>
              {mode === 'new' ? (
                <>
                  <Button
                    type="button"
                    variant="outline"
                    disabled={pending}
                    onClick={() => draft.mutate()}
                  >
                    Save draft
                  </Button>
                  <Button
                    type="button"
                    disabled={pending}
                    onClick={() => submit.mutate()}
                  >
                    Submit
                  </Button>
                </>
              ) : (
                <Button
                  type="button"
                  disabled={pending}
                  onClick={() => {
                    if (!reason.trim()) {
                      setError('Say why you are correcting this.');
                      return;
                    }
                    correct.mutate();
                  }}
                >
                  Save correction
                </Button>
              )}
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </CardContent>
    </Card>
  );
}
