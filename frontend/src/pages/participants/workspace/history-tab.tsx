import { useAuth } from '@/auth/auth-context';
import { useQueryClient } from '@tanstack/react-query';
import { Badge } from '@/components/ui/badge';
import { DataCard } from '@/components/data-card';
import { EmptyState, ErrorState, LoadingState } from '@/components/states';
import { CvEditor } from '../cv/cv-editor';
import { cvPaths, type Fact } from '../cv/cv-types';
import { useCv, useProfile } from './queries';
import { entryStatus } from './readiness';
import { shortDate, type Detail } from './types';

export function Check({ f }: { f: Fact }) {
  const s = entryStatus(f);
  if (s === 'verified')
    return (
      <Badge variant="success" appearance="light" size="sm">
        Verified
      </Badge>
    );
  if (s === 'needs_reassessment')
    return (
      <Badge variant="warning" appearance="light" size="sm">
        Needs reassessment
      </Badge>
    );
  if (s === 'rejected')
    return (
      <Badge variant="destructive" appearance="light" size="sm">
        Rejected
      </Badge>
    );
  if (s === 'pending')
    return (
      <Badge variant="info" appearance="light" size="sm">
        Pending check
      </Badge>
    );
  return (
    <Badge variant="secondary" appearance="light" size="sm">
      {f.source === 'youth' ? 'Self-reported' : 'Not verified'}
    </Badge>
  );
}

const range = (a?: string | null, b?: string | null, current?: boolean) =>
  [shortDate(a), current ? 'present' : shortDate(b)]
    .filter(Boolean)
    .join(' to ');

/**
 * Education, work, practical experience, certifications and languages, newest first, each with
 * how staff checked it. Staff who may edit add, change and remove entries right here; it is the
 * same editor (and the same save) as the CV Profile tab, so the two never disagree.
 */
export function HistoryTab({ p }: { p: Detail }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const q = useProfile(p.id);
  const cv = useCv(p.id);
  if (!can('participants.view_profile'))
    return (
      <EmptyState
        title="Not available for your role"
        hint="Your role cannot view skills and readiness."
      />
    );
  if (q.isError)
    return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  if (!q.data) return <LoadingState />;
  const training = p.enrollments.filter((e) => e.course || e.institution);
  const changed = () => {
    void qc.invalidateQueries({ queryKey: ['participant-profile', p.id] });
    void qc.invalidateQueries({ queryKey: ['participant-cv', p.id] });
  };

  return (
    <div className="space-y-5">
      <CvEditor
        sections="history"
        paths={cvPaths(p.id, false)}
        profile={q.data}
        cv={cv.data}
        photoVersion={0}
        onChanged={changed}
        badge={(f) => <Check f={f} />}
        readOnly={!can('participants.edit')}
      />
      {training.length > 0 && (
        <DataCard
          title="Project training"
          description="Courses taken through a project enrolment. Change them on the enrolment."
        >
          <ul className="divide-y divide-border text-sm">
            {training.map((e) => (
              <li key={e.id} className="space-y-0.5 p-4">
                <p className="font-medium break-words">
                  {e.course || e.project}
                </p>
                <p className="break-words text-muted-foreground">
                  {[e.institution, e.project].filter(Boolean).join(', ')}
                </p>
                {range(e.enrolled_on, e.completed_on) && (
                  <p className="text-xs text-muted-foreground">
                    {range(e.enrolled_on, e.completed_on)}
                  </p>
                )}
              </li>
            ))}
          </ul>
        </DataCard>
      )}
    </div>
  );
}
