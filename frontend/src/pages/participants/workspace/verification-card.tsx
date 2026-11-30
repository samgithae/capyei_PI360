import { useState } from 'react';
import { useAuth } from '@/auth/auth-context';
import { errorText } from '@/pages/cases/case-shared';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '@/lib/api';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

interface Body {
  verified: boolean;
  via: '' | 'signup' | 'portal' | 'officer';
  required: boolean;
  note: string;
}

export const viaText = (via: Body['via']) =>
  ({
    signup: 'the youth confirmed it when signing up',
    portal: 'the youth activated their portal account',
    officer: 'an officer checked it',
    '': '',
  })[via];

/** E-mail verification status (item 5). Phone is added when an SMS channel exists. */
export function VerificationCard({ participantId }: { participantId: string }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const path = `/participants/${participantId}/contact-verification`;
  const q = useQuery({
    queryKey: ['contact-verification', participantId],
    queryFn: () => api<Body>(path),
    enabled: can('participants.view'),
  });
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const save = useMutation({
    mutationFn: () =>
      api<Body>(path, { method: 'PUT', body: JSON.stringify({ note }) }),
    onSuccess: () => {
      setNote('');
      setError('');
      qc.invalidateQueries({
        queryKey: ['contact-verification', participantId],
      });
    },
    onError: (e) => setError(errorText(e)),
  });
  const d = q.data;
  if (!d) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>E-mail verification</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        {d.verified ? (
          <p>
            E-mail verified: {viaText(d.via)}.{d.note ? ` Note: ${d.note}` : ''}
          </p>
        ) : (
          <p>
            E-mail not verified.{' '}
            {d.required
              ? 'Verification is required, so this youth is left out of suggestions.'
              : 'Verification is not required yet.'}
          </p>
        )}
        {!d.verified && can('participants.edit') && (
          <div className="space-y-1.5">
            <Label htmlFor="verify-note">How did you check it?</Label>
            <div className="flex gap-2">
              <Input
                id="verify-note"
                value={note}
                maxLength={300}
                onChange={(e) => setNote(e.target.value)}
              />
              <Button
                variant="outline"
                disabled={save.isPending}
                onClick={() => save.mutate()}
              >
                Record as verified
              </Button>
            </div>
            {error && (
              <p role="alert" className="text-destructive">
                {error}
              </p>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
