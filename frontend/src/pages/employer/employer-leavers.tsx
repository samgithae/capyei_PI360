import { useState } from 'react';
import { useAuth } from '@/auth/auth-context';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Helmet } from 'react-helmet-async';
import { toast } from 'sonner';
import { api, ApiError, post } from '@/lib/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Label } from '@/components/ui/label';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Textarea } from '@/components/ui/textarea';
import { DataCard } from '@/components/data-card';
import { FormModal } from '@/components/shared/modals';
import { PageHeader } from '@/components/shared/page-header';
import { SelectField } from '@/components/shared/select-field';
import { EmptyState, ErrorState, LoadingState } from '@/components/states';

interface Leaver {
  id: string;
  name: string;
  designation: string;
  start_date: string | null;
  end_date: string;
  reviewed: boolean;
}

const RATINGS = [
  { id: '5', name: '5 – Very good' },
  { id: '4', name: '4 – Good' },
  { id: '3', name: '3 – Fair' },
  { id: '2', name: '2 – Poor' },
  { id: '1', name: '1 – Very poor' },
];

/** Past employees at this company. The company rates each one once; only PI 360 staff read it. */
export function EmployerLeaversPage() {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [target, setTarget] = useState<Leaver | null>(null);
  const [rating, setRating] = useState('');
  const [comment, setComment] = useState('');
  const [error, setError] = useState('');
  const list = useQuery({
    queryKey: ['employer-leavers'],
    queryFn: () => api<{ results: Leaver[] }>('/employer/leavers'),
  });
  const send = useMutation({
    mutationFn: () =>
      post(`/employer/leavers/${target!.id}/review`, {
        rating: Number(rating),
        comment: comment.trim(),
      }),
    onSuccess: () => {
      toast.success('Thank you. Your rating was sent to PI 360 staff.');
      setTarget(null);
      void qc.invalidateQueries({ queryKey: ['employer-leavers'] });
    },
    onError: (e) =>
      setError(
        e instanceof ApiError ? e.message : 'Could not send. Try again.',
      ),
  });
  const open = (l: Leaver) => {
    setTarget(l);
    setRating('');
    setComment('');
    setError('');
  };
  const canRate = can('employer.review_leavers');
  const rows = list.data?.results ?? [];

  return (
    <div className="container-fluid space-y-5">
      <Helmet>
        <title>Past employees</title>
      </Helmet>
      <PageHeader
        crumbs={[{ label: 'Company' }, { label: 'Past employees' }]}
        title="Past employees"
        description="Young people placed with you whose job has ended. Rate each one once. Only PI 360 staff can read your rating; the young person and other companies never see it."
      />
      <DataCard>
        {list.isLoading ? (
          <LoadingState />
        ) : list.isError ? (
          <ErrorState error={list.error} onRetry={() => list.refetch()} />
        ) : rows.length === 0 ? (
          <div className="p-5">
            <EmptyState title="No past employees yet" />
          </div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Job</TableHead>
                <TableHead>Worked</TableHead>
                <TableHead>Rating</TableHead>
                <TableHead />
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((l) => (
                <TableRow key={l.id}>
                  <TableCell className="font-medium">{l.name || '–'}</TableCell>
                  <TableCell>{l.designation || '–'}</TableCell>
                  <TableCell>
                    {l.start_date ?? '?'} to {l.end_date}
                  </TableCell>
                  <TableCell>
                    {l.reviewed ? (
                      <Badge variant="success" appearance="light">
                        Sent
                      </Badge>
                    ) : (
                      <Badge variant="secondary" appearance="light">
                        Not rated
                      </Badge>
                    )}
                  </TableCell>
                  <TableCell className="text-end">
                    {!l.reviewed && canRate && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => open(l)}
                      >
                        Rate
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </DataCard>

      <FormModal
        open={target !== null}
        onOpenChange={(o) => !o && setTarget(null)}
        title={target ? `Rate ${target.name || 'this employee'}` : ''}
        description="One rating, sent once. It cannot be changed afterwards."
        submitLabel="Send rating"
        pending={send.isPending}
        error={error}
        onSubmit={() => {
          if (!rating) return setError('Choose a rating.');
          setError('');
          send.mutate();
        }}
      >
        <div className="space-y-1.5">
          <Label>
            Rating <span className="text-destructive">*</span>
          </Label>
          <SelectField
            label="Choose a rating"
            value={rating}
            options={RATINGS}
            onChange={setRating}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="leaver-comment">Comment (optional)</Label>
          <Textarea
            id="leaver-comment"
            rows={4}
            maxLength={1000}
            value={comment}
            onChange={(e) => setComment(e.target.value)}
          />
        </div>
      </FormModal>
    </div>
  );
}
