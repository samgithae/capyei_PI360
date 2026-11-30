import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { api, ApiError } from '@/lib/api';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { DataCard } from '@/components/data-card';
import { SelectField } from '@/components/shared/select-field';

interface Doc {
  disability: 'not_recorded' | 'yes' | 'no';
  description: string;
}

const OPTIONS = [
  { id: 'not_recorded', name: 'Not answered' },
  { id: 'yes', name: 'Yes' },
  { id: 'no', name: 'No' },
];

/**
 * The youth's own disability answer (D-082): Yes or No, with a short description of the disability
 * or any support they need. Optional, and there is no "prefer not to say": leaving it unanswered
 * is that choice. The card hides itself while the server switch is off (the route answers 404).
 * Every view and change is logged.
 */
export function MyDisabilityCard() {
  const qc = useQueryClient();
  const key = ['youth-disability'];
  const doc = useQuery({
    queryKey: key,
    queryFn: () => api<Doc>('/youth/disability'),
    retry: false,
    // Each read is logged, so do not re-read on every window focus.
    refetchOnWindowFocus: false,
    staleTime: Infinity,
  });
  const [answer, setAnswer] = useState<Doc['disability']>('not_recorded');
  const [description, setDescription] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    if (doc.data) {
      setAnswer(doc.data.disability);
      setDescription(doc.data.description);
    }
  }, [doc.data]);

  const save = useMutation({
    mutationFn: () =>
      api<Doc>('/youth/disability', {
        method: 'PUT',
        body: JSON.stringify({ disability: answer, description }),
      }),
    onSuccess: (d) => {
      qc.setQueryData(key, d);
      setError('');
      toast.success('Your answer is saved.');
    },
    onError: (e) =>
      setError(e instanceof ApiError ? e.message : 'Could not save.'),
  });

  if (doc.error instanceof ApiError && doc.error.status === 404) return null;
  if (doc.isLoading || !doc.data) return null;
  const dirty =
    answer !== doc.data.disability ||
    (answer === 'yes' ? description : '') !== doc.data.description;
  return (
    <DataCard title="Disability and support">
      <form
        className="space-y-3 p-5"
        onSubmit={(e) => {
          e.preventDefault();
          setError('');
          save.mutate();
        }}
      >
        <p className="text-sm text-muted-foreground">
          This is optional. It helps the project plan any support you need. Only
          authorised staff can see it, and each time it is opened or changed,
          that is recorded. You can change or clear your answer at any time.
        </p>
        <div className="space-y-1.5">
          <Label>Do you have a disability?</Label>
          <SelectField
            label="Do you have a disability?"
            value={answer}
            options={OPTIONS}
            onChange={(x) => setAnswer(x as Doc['disability'])}
          />
        </div>
        {answer === 'yes' && (
          <div className="space-y-1.5">
            <Label htmlFor="my-disability-description">
              Describe it, or the support you need (optional)
            </Label>
            <Input
              id="my-disability-description"
              maxLength={300}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>
        )}
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <Button type="submit" disabled={!dirty || save.isPending}>
          Save answer
        </Button>
      </form>
    </DataCard>
  );
}
