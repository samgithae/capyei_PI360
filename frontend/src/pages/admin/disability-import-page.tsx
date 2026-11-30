import { useState } from 'react';
import { errorText } from '@/pages/cases/case-shared';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Helmet } from 'react-helmet-async';
import { toast } from 'sonner';
import { api } from '@/lib/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Section } from '@/components/shared/info-card';
import { PageHeader } from '@/components/shared/page-header';
import { ErrorState, LoadingState } from '@/components/states';

type Column = { key: string; rows: number; candidate: boolean };
type Result = {
  key: string;
  would_set: number;
  unmatched: number;
  already_recorded: number;
  set: number;
};

const words = (text: string) =>
  text
    .split(',')
    .map((w) => w.trim())
    .filter(Boolean);

/** Copy historical disability answers from an imported sheet column (NEW-042). Two steps:
 *  a dry run that changes nothing, then an approved run. Only counts are ever shown. */
export function DisabilityImportPage() {
  const [key, setKey] = useState('');
  const [yes, setYes] = useState('yes');
  const [no, setNo] = useState('no');
  const [result, setResult] = useState<Result | null>(null);
  const [dry, setDry] = useState(true);
  const q = useQuery({
    queryKey: ['disability-import-columns'],
    queryFn: () =>
      api<{ columns: Column[] }>('/participants/disability-import'),
  });
  const run = useMutation({
    mutationFn: (approved: boolean) =>
      api<Result>('/participants/disability-import', {
        method: 'POST',
        body: JSON.stringify({
          key,
          yes_words: words(yes),
          no_words: words(no),
          approved,
        }),
      }),
    onSuccess: (r, approved) => {
      setResult(r);
      setDry(!approved);
      if (approved) toast.success(`${r.set} answers copied.`);
    },
    onError: (e) => toast.error(errorText(e)),
  });

  return (
    <div className="container-fluid space-y-5">
      <Helmet>
        <title>Import disability answers | PI 360</title>
      </Helmet>
      <PageHeader
        crumbs={[
          { label: 'Administration', to: '/administration' },
          { label: 'Import disability answers' },
        ]}
        title="Import disability answers"
        description="Copy Yes or No answers from a column of an imported sheet. Nothing is changed until you approve the run, answers already recorded are never overwritten, and only counts are shown or logged."
      />
      {q.isError && (
        <ErrorState error={q.error} onRetry={() => void q.refetch()} />
      )}
      {q.isPending && <LoadingState />}
      {q.data && (
        <>
          <Section title="1. Choose the column" flush>
            {q.data.columns.length === 0 ? (
              <p className="p-4 text-sm text-muted-foreground">
                No imported sheet has extra columns, so there is nothing to
                copy.
              </p>
            ) : (
              <ul className="divide-y">
                {q.data.columns.map((c) => (
                  <li
                    key={c.key}
                    className="flex items-center justify-between gap-3 p-3 text-sm"
                  >
                    <span>
                      {c.key}{' '}
                      {c.candidate && (
                        <Badge variant="info">Looks relevant</Badge>
                      )}
                      <span className="ml-2 text-muted-foreground">
                        {c.rows} rows
                      </span>
                    </span>
                    <Button
                      size="sm"
                      variant={key === c.key ? 'primary' : 'outline'}
                      onClick={() => {
                        setKey(c.key);
                        setResult(null);
                      }}
                    >
                      {key === c.key ? 'Chosen' : 'Choose'}
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </Section>
          <Section title="2. Say which words mean Yes and No">
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor="yes-words">Words that mean Yes</Label>
                <Input
                  id="yes-words"
                  value={yes}
                  onChange={(e) => setYes(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="no-words">Words that mean No</Label>
                <Input
                  id="no-words"
                  value={no}
                  onChange={(e) => setNo(e.target.value)}
                />
              </div>
            </div>
            <p className="mt-2 text-xs text-muted-foreground">
              Separate words with commas. A cell in neither list is left alone
              and counted as unmatched.
            </p>
            <div className="mt-3 flex gap-2">
              <Button
                variant="outline"
                disabled={!key || run.isPending}
                onClick={() => run.mutate(false)}
              >
                Check first (changes nothing)
              </Button>
              <Button
                disabled={!key || run.isPending || !result || !dry}
                onClick={() => run.mutate(true)}
              >
                Approve and copy answers
              </Button>
            </div>
          </Section>
          {result && (
            <Section title={dry ? 'Check result' : 'Copied'}>
              <ul className="space-y-1 text-sm">
                <li>
                  {dry ? 'Would be set' : 'Copied'}:{' '}
                  <strong>{dry ? result.would_set : result.set}</strong>
                </li>
                <li>
                  Left alone, answer not recognised:{' '}
                  <strong>{result.unmatched}</strong>
                </li>
                <li>
                  Left alone, already recorded:{' '}
                  <strong>{result.already_recorded}</strong>
                </li>
              </ul>
            </Section>
          )}
        </>
      )}
    </div>
  );
}
