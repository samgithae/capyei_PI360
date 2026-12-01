import { CvCompletion } from '@/pages/participants/cv/cv-completion';
import type { CvDoc, CvProfileData } from '@/pages/participants/cv/cv-types';
import type { Availability } from '@/pages/participants/workspace/availability-card';
import { StatTile } from '@/pages/participants/workspace/stat-tile';
import { useQuery } from '@tanstack/react-query';
import { ArrowRight, CalendarClock, CheckCircle2, Circle } from 'lucide-react';
import { Link, useNavigate } from 'react-router';
import { api } from '@/lib/api';
import { DataCard } from '@/components/data-card';
import type { Journey } from './journey';
import { MyAvailability } from './my-availability';

export type MyTab = 'overview' | 'cv' | 'details';

/** The CV sections staff can check, in the order they appear on the CV. */
const SECTIONS: { key: keyof CvProfileData; label: string }[] = [
  { key: 'qualifications', label: 'Education' },
  { key: 'experience', label: 'Work experience' },
  { key: 'practical', label: 'Internships and practical experience' },
  { key: 'skills', label: 'Skills' },
  { key: 'certifications', label: 'Certifications' },
  { key: 'languages', label: 'Languages' },
];

/** How many entries of each section staff have checked. Only sections with entries. */
export function checkedBySection(p: CvProfileData) {
  return SECTIONS.map(({ key, label }) => {
    const rows = (p[key] ?? []) as { verified: boolean }[];
    return {
      label,
      total: rows.length,
      checked: rows.filter((r) => r.verified).length,
    };
  }).filter((s) => s.total > 0);
}

function when(at: string) {
  return new Date(at).toLocaleString(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

/**
 * The youth's own overview: how complete the CV is, how much staff have checked, where the
 * opportunities stand and what to do next. Each is a real count; nothing is blended into a score.
 */
export function MyOverview({
  cv,
  profile,
  go,
  openEditor,
}: {
  cv: CvDoc | undefined;
  profile: CvProfileData | undefined;
  go: (tab: MyTab) => void;
  openEditor: () => void;
}) {
  const navigate = useNavigate();
  const journey = useQuery({
    queryKey: ['youth-journey'],
    queryFn: () => api<Journey>('/youth/journey'),
    retry: false,
  });
  const avail = useQuery({
    queryKey: ['youth-availability'],
    queryFn: () => api<Availability>('/youth/availability'),
  });

  const sections = profile ? checkedBySection(profile) : [];
  const total = sections.reduce((n, s) => n + s.total, 0);
  const checked = sections.reduce((n, s) => n + s.checked, 0);
  const percent = cv?.completeness?.percent;
  const missing = cv?.completeness?.missing ?? [];
  const upcoming = (journey.data?.items ?? []).filter(
    (i) =>
      !i.ended &&
      i.interview &&
      new Date(i.interview.at).getTime() > Date.now(),
  );

  const next: {
    key: string;
    text: React.ReactNode;
    action?: React.ReactNode;
  }[] = [];
  for (const i of upcoming)
    next.push({
      key: `interview-${i.id}`,
      text: (
        <>
          <CalendarClock
            className="me-1 inline size-4 text-primary"
            aria-hidden
          />
          Interview for <span className="font-medium">{i.opportunity}</span> at{' '}
          {i.employer}, {when(i.interview!.at)}
          {i.interview!.place && `, ${i.interview!.place}`}.
        </>
      ),
      action: (
        <Link
          className="text-primary hover:underline"
          to={`/me/opportunities/${i.id}`}
        >
          See details
        </Link>
      ),
    });
  for (const m of missing.slice(0, 3))
    next.push({
      key: `cv-${m.key}`,
      text: (
        <>
          Add <span className="font-medium">{m.label.toLowerCase()}</span> to
          your CV. <span className="text-muted-foreground">{m.hint}</span>
        </>
      ),
      action: (
        <button
          type="button"
          className="text-primary hover:underline"
          onClick={openEditor}
        >
          Add it
        </button>
      ),
    });
  if (avail.data && !avail.data.open)
    next.push({
      key: 'closed',
      text: 'You are not open for new opportunities, so officers will not put you forward. Turn it on below when you are ready.',
    });
  if (total > checked)
    next.push({
      key: 'unchecked',
      text: `${total - checked} of your CV entries are not checked by staff yet. Your officer checks them against your documents, such as certificates and letters, so keep those ready.`,
    });

  return (
    <div className="space-y-5">
      {cv && <CvCompletion cv={cv} onEdit={openEditor} />}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile
          label="CV complete"
          value={percent === undefined ? '–' : `${percent}%`}
          tone={percent === 100 ? 'success' : 'default'}
          onClick={() => go('cv')}
        />
        <StatTile
          label="Entries checked by staff"
          value={profile ? `${checked} of ${total}` : '–'}
          tone={total > 0 && checked === total ? 'success' : 'default'}
          onClick={() => go('cv')}
        />
        <StatTile
          label="Opportunities referred"
          value={journey.data?.counts.referred ?? '–'}
          onClick={() => navigate('/me/opportunities')}
        />
        <StatTile
          label="Open for opportunities"
          value={avail.data ? (avail.data.open ? 'Yes' : 'No') : '–'}
          tone={
            avail.data ? (avail.data.open ? 'success' : 'warning') : 'default'
          }
        />
      </div>

      <DataCard title="What to do next">
        <div className="p-5 text-sm">
          {next.length === 0 ? (
            <p className="text-muted-foreground">
              Nothing to do right now. Keep your details up to date so your
              officer can find the right fit for you.
            </p>
          ) : (
            <ul className="space-y-3">
              {next.map((n) => (
                <li
                  key={n.key}
                  className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1"
                >
                  <span className="min-w-0 flex-1">{n.text}</span>
                  {n.action && (
                    <span className="inline-flex min-h-11 items-center gap-1 sm:min-h-0">
                      {n.action}
                      <ArrowRight
                        className="size-3.5 text-primary"
                        aria-hidden
                      />
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      </DataCard>

      <div className="grid gap-5 lg:grid-cols-2">
        <MyAvailability />
        <DataCard title="What staff have checked">
          <div className="space-y-3 p-5 text-sm">
            {sections.length === 0 ? (
              <p className="text-muted-foreground">
                Nothing on your CV yet. Add your education, skills and work
                experience first.
              </p>
            ) : (
              <ul className="space-y-2">
                {sections.map((s) => {
                  const all = s.checked === s.total;
                  return (
                    <li key={s.label} className="flex items-center gap-2">
                      {all ? (
                        <CheckCircle2
                          className="size-4 shrink-0 text-success"
                          aria-hidden
                        />
                      ) : (
                        <Circle
                          className="size-4 shrink-0 text-muted-foreground"
                          aria-hidden
                        />
                      )}
                      <span className="flex-1">{s.label}</span>
                      <span className="text-muted-foreground tabular-nums">
                        {s.checked} of {s.total} checked
                      </span>
                    </li>
                  );
                })}
              </ul>
            )}
            <p className="text-xs text-muted-foreground">
              Checked means your officer confirmed the entry, for example
              against a certificate. If you change a checked entry, it is
              checked again.
            </p>
          </div>
        </DataCard>
      </div>
    </div>
  );
}
