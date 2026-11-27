import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { ApiError, post } from '@/lib/api';
import { Button } from '@/components/ui/button';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';

const RATINGS = ['Very poor', 'Poor', 'Fair', 'Good', 'Very good'];

/** One form per ended placement. Once sent it is shown, not edited. */
export function ExitFeedbackForm({ placementId }: { placementId: string }) {
  const qc = useQueryClient();
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState('');
  const [error, setError] = useState('');
  const send = useMutation({
    mutationFn: () =>
      post(`/youth/placement/${placementId}/exit-feedback`, {
        rating,
        comment,
      }),
    onSuccess: () => {
      toast.success('Thank you. Your feedback is saved.');
      void qc.invalidateQueries({ queryKey: ['youth-placement'] });
    },
    onError: (e) =>
      setError(e instanceof ApiError ? e.message : 'Could not send.'),
  });

  return (
    <form
      className="space-y-3 border-t p-5"
      onSubmit={(e) => {
        e.preventDefault();
        setError('');
        if (!rating) return setError('Choose how this job was for you.');
        send.mutate();
      }}
    >
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">
          How was this job for you?
        </legend>
        <div className="flex flex-wrap gap-4">
          {RATINGS.map((label, i) => (
            <label key={label} className="flex items-center gap-1.5 text-sm">
              <input
                type="radio"
                name={`rating-${placementId}`}
                value={i + 1}
                checked={rating === i + 1}
                onChange={() => setRating(i + 1)}
              />
              {i + 1} – {label}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="space-y-1.5">
        <Label htmlFor={`fb-${placementId}`}>
          Anything you want to tell us (optional)
        </Label>
        <Textarea
          id={`fb-${placementId}`}
          maxLength={1000}
          value={comment}
          onChange={(e) => setComment(e.target.value)}
        />
        <p className="text-xs text-muted-foreground">
          Your comment is kept private to the programme team.
        </p>
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <Button type="submit" disabled={send.isPending}>
        Send feedback
      </Button>
    </form>
  );
}
