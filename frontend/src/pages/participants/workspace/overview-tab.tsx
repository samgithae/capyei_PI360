import { useAuth } from '@/auth/auth-context';
import { BadgeCheck, CheckCircle2, Circle } from 'lucide-react';
import { Link } from 'react-router';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { DataCard } from '@/components/data-card';
import { StatusBadge } from '@/components/shared/status-badge';
import { EmptyState, ErrorState, LoadingState } from '@/components/states';
import { LEVELS } from '../capability-fields';
import { ActivityFeed } from './activity';
import {
  useCv,
  useParticipantPlacements,
  useParticipantReferrals,
  useProfile,
  type PlacementRow,
  type ReferralRow,
} from './queries';
import {
  entryStatus,
  isOpenStage,
  placementIndicators,
  verificationCounts,
  type TabId,
} from './readiness';
import { StatTile } from './stat-tile';
import { monthsText, shortDate, type Detail } from './types';

/** Where each missing CV essential is fixed: contact details live on the edit page. */
const fixLink = (id: string, key: string) =>
  key === 'contact' ? `/youth/${id}/edit` : '?tab=cv&cv=edit';

const daysSince = (iso: string) =>
  Math.max(0, Math.floor((Date.now() - Date.parse(iso)) / 86_400_000));

/** The placement now, else the referral most recently moved; never a guess. */
function PlacementSnapshot({
  placements,
  referrals,
  go,
}: {
  placements: PlacementRow[];
  referrals: ReferralRow[];
  go: (tab: TabId) => void;
}) {
  const current = placements.find((x) => x.current);
  const open = referrals.filter((r) => isOpenStage(r.stage));
  const latest = referrals
    .slice()
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at))[0];
  const interviews = referrals.filter((r) => r.stage === 'interview').length;

  if (!current && !latest)
    return (
      <p className="text-muted-foreground">
        Not placed and not referred to any opportunity yet.
      </p>
    );
  return (
    <div className="space-y-4">
      {current && (
        <div className="space-y-1">
          <p className="text-xs text-muted-foreground">Current placement</p>
          <p className="font-medium break-words">
            {current.designation || current.pathway_label}
            {current.employer && (
              <span className="font-normal text-muted-foreground">
                {' '}
                at {current.employer}
              </span>
            )}
          </p>
          <p className="text-xs text-muted-foreground">
            {[
              current.pathway_label,
              current.start_date
                ? `since ${shortDate(current.start_date)}`
                : '',
            ]
              .filter(Boolean)
              .join(' · ')}
          </p>
          {!current.verified && (
            <p className="text-xs text-warning">Placement not verified yet.</p>
          )}
        </div>
      )}
      {latest && (
        <div className="space-y-1">
          <p className="text-xs text-muted-foreground">Latest referral</p>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Link
              className="min-w-0 font-medium break-words hover:text-primary"
              to={`/referrals/${latest.id}`}
            >
              {latest.opportunity}{' '}
              <span className="font-normal text-muted-foreground">
                {latest.employer}
              </span>
            </Link>
            <StatusBadge status={latest.stage} label={latest.stage_label} />
          </div>
          <p className="text-xs text-muted-foreground">
            Last updated {shortDate(latest.updated_at)}
            {isOpenStage(latest.stage) &&
              ` (${daysSince(latest.updated_at)} days ago)`}
            {latest.assigned_to ? ` · Officer: ${latest.assigned_to}` : ''}
          </p>
        </div>
      )}
      <p className="text-xs text-muted-foreground">
        {open.length} active referral{open.length === 1 ? '' : 's'}
        {interviews > 0 ? `, ${interviews} at interview` : ''}.{' '}
        <Button
          variant="ghost"
          size="sm"
          className="h-auto p-0 align-baseline text-primary"
          onClick={() => go('referrals')}
        >
          See all referrals
        </Button>
      </p>
    </div>
  );
}

/**
 * One screen answering "where does this youth stand?". Three separate things, never blended
 * into one score: how complete the CV is, how much staff have checked, and which plain
 * placement steps are still open. Every number is a count of real records.
 */
export function OverviewTab({
  p,
  go,
}: {
  p: Detail;
  go: (tab: TabId) => void;
}) {
  const { can } = useAuth();
  const canProfile = can('participants.view_profile');
  const canRefs = can('referrals.view');
  const canPlacements = can('placements.view');
  const cv = useCv(p.id);
  const profile = useProfile(p.id);
  const refs = useParticipantReferrals(p.id);
  const placements = useParticipantPlacements(p.id);
  const rows = refs.data?.results ?? [];
  const open = rows.filter((r) => isOpenStage(r.stage));

  if (canProfile && (cv.isError || profile.isError))
    return (
      <ErrorState
        error={cv.error ?? profile.error}
        onRetry={() => {
          void cv.refetch();
          void profile.refetch();
        }}
      />
    );
  if (canProfile && (!cv.data || !profile.data)) return <LoadingState />;

  const prof = profile.data;
  const doc = cv.data;
  const counts = prof ? verificationCounts(prof) : null;
  const indicators =
    doc && prof
      ? placementIndicators(doc, prof, refs.data ? open.length : null)
      : [];
  const latestWork = prof?.experience
    .slice()
    .sort((a, b) => (b.start_date ?? '').localeCompare(a.start_date ?? ''))[0];
  const topEducation = prof?.qualifications
    .slice()
    .sort(
      (a, b) =>
        (b.year_awarded ?? b.start_year ?? 0) -
        (a.year_awarded ?? a.start_year ?? 0),
    )[0];
  const enrolment = p.enrollments[0];
  const skills = prof?.skills ?? [];
  const verifiedSkills = skills.filter(
    (s) => entryStatus(s) === 'verified',
  ).length;

  return (
    <div className="space-y-5">
      {prof && (
        <section
          aria-label="Candidate snapshot"
          className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-7"
        >
          <StatTile
            label="Education"
            value={prof.qualifications.length}
            onClick={() => go('history')}
          />
          <StatTile
            label="Work experience"
            value={prof.experience.length}
            onClick={() => go('history')}
          />
          <StatTile
            label="Internships and practical"
            value={prof.practical.length}
            onClick={() => go('history')}
          />
          <StatTile
            label="Skills"
            value={prof.skills.length}
            onClick={() => go('skills')}
          />
          <StatTile
            label="Certifications"
            value={prof.certifications.length}
            onClick={() => go('history')}
          />
          <StatTile
            label="Languages"
            value={prof.languages.length}
            onClick={() => go('cv')}
          />
          {canRefs && (
            <StatTile
              label="Referrals"
              value={refs.data ? refs.data.total : '...'}
              onClick={() => go('referrals')}
            />
          )}
        </section>
      )}

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="min-w-0 space-y-5 lg:col-span-2">
          {doc && prof && (
            <DataCard
              title="Profile summary"
              toolbar={
                <Button size="sm" variant="ghost" onClick={() => go('cv')}>
                  Open CV
                </Button>
              }
            >
              <div className="space-y-4 p-5 text-sm">
                {doc.summary ? (
                  <p className="break-words whitespace-pre-line">
                    {doc.summary}
                  </p>
                ) : (
                  <p className="text-muted-foreground">
                    No professional summary yet.
                  </p>
                )}
                <dl className="grid gap-3 sm:grid-cols-2">
                  <div className="min-w-0">
                    <dt className="text-xs text-muted-foreground">
                      Highest or latest education
                    </dt>
                    <dd className="break-words">
                      {topEducation
                        ? [
                            topEducation.title || topEducation.level,
                            topEducation.institution,
                          ]
                            .filter(Boolean)
                            .join(', ')
                        : 'Not recorded'}
                    </dd>
                  </div>
                  <div className="min-w-0">
                    <dt className="text-xs text-muted-foreground">
                      Most recent work
                    </dt>
                    <dd className="break-words">
                      {latestWork
                        ? `${latestWork.role_title}${latestWork.employer_name ? `, ${latestWork.employer_name}` : ''} (${monthsText(latestWork.months)})`
                        : prof.readiness.no_work_experience
                          ? 'No formal work experience yet'
                          : 'Not recorded'}
                    </dd>
                  </div>
                  <div className="min-w-0">
                    <dt className="text-xs text-muted-foreground">
                      Available from
                    </dt>
                    <dd>
                      {prof.readiness.available_from
                        ? shortDate(prof.readiness.available_from)
                        : 'Not recorded'}
                    </dd>
                  </div>
                  <div className="min-w-0">
                    <dt className="text-xs text-muted-foreground">
                      Preferred roles
                    </dt>
                    <dd className="break-words">
                      {prof.readiness.preferred_roles.join(', ') ||
                        'Not recorded'}
                    </dd>
                  </div>
                </dl>
              </div>
            </DataCard>
          )}

          {prof && (
            <DataCard
              title="Skills"
              description={
                skills.length
                  ? `${verifiedSkills} of ${skills.length} verified by staff`
                  : undefined
              }
              toolbar={
                <Button size="sm" variant="ghost" onClick={() => go('skills')}>
                  Verify skills
                </Button>
              }
            >
              <div className="flex flex-wrap gap-2 p-5 text-sm">
                {skills.length === 0 && (
                  <span className="text-muted-foreground">
                    No skills listed.
                  </span>
                )}
                {skills.map((s) => {
                  const ok = entryStatus(s) === 'verified';
                  const level = LEVELS.find(
                    (l) => l.id === String(s.proficiency),
                  )?.name;
                  return (
                    <Badge
                      key={s.id ?? s.skill}
                      variant={ok ? 'success' : 'secondary'}
                      appearance="light"
                      className="max-w-full"
                      title={`${ok ? 'Verified' : 'Not verified'}${level ? ` · ${level}` : ''}`}
                    >
                      {ok && <BadgeCheck className="size-3" aria-hidden />}
                      <span className="truncate">{s.skill}</span>
                      <span className="sr-only">
                        {ok ? ' (verified)' : ' (not verified)'}
                      </span>
                    </Badge>
                  );
                })}
              </div>
            </DataCard>
          )}

          {(canRefs || canPlacements) && (
            <DataCard title="Placement and referrals">
              <div className="p-5 text-sm">
                {refs.isError || placements.isError ? (
                  <ErrorState
                    error={refs.error ?? placements.error}
                    onRetry={() => {
                      void refs.refetch();
                      void placements.refetch();
                    }}
                  />
                ) : (canRefs && !refs.data) ||
                  (canPlacements && !placements.data) ? (
                  <LoadingState rows={2} />
                ) : (
                  <PlacementSnapshot
                    placements={placements.data?.results ?? []}
                    referrals={rows}
                    go={go}
                  />
                )}
              </div>
            </DataCard>
          )}

          {canProfile && (
            <DataCard title="Recent activity">
              <div className="p-5">
                <ActivityFeed id={p.id} referrals={rows} limit={5} />
              </div>
            </DataCard>
          )}
        </div>

        <div className="min-w-0 space-y-5">
          {doc && (
            <DataCard
              title="CV completeness"
              description="The four CV essentials. Having no work experience does not lower it."
            >
              <div className="space-y-3 p-5 text-sm">
                <p className="text-2xl font-semibold">
                  {doc.completeness.percent}%
                </p>
                <div
                  role="progressbar"
                  aria-valuenow={doc.completeness.percent}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label="CV completeness"
                  className="h-2 overflow-hidden rounded-full bg-muted"
                >
                  <div
                    className="h-full rounded-full bg-primary"
                    style={{ width: `${doc.completeness.percent}%` }}
                  />
                </div>
                {doc.completeness.missing.length > 0 ? (
                  <ul className="space-y-2">
                    {doc.completeness.missing.map((m) => (
                      <li key={m.key} className="flex items-start gap-2">
                        <Circle className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                        <div className="min-w-0 flex-1">
                          <p className="font-medium">{m.label}</p>
                          <p className="text-xs break-words text-muted-foreground">
                            {m.hint}
                          </p>
                        </div>
                        {can('participants.edit') && (
                          <Button asChild size="sm" variant="ghost">
                            <Link to={fixLink(p.id, m.key)}>Add</Link>
                          </Button>
                        )}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-muted-foreground">Essentials in place.</p>
                )}
              </div>
            </DataCard>
          )}

          {counts && (
            <DataCard title="Verification">
              <div className="space-y-2 p-5 text-sm">
                {counts.total === 0 ? (
                  <p className="text-muted-foreground">
                    Nothing to verify yet.
                  </p>
                ) : (
                  <>
                    <p>
                      <span className="text-2xl font-semibold">
                        {counts.verified}
                      </span>{' '}
                      of {counts.total} entries verified
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {[
                        counts.pending && `${counts.pending} pending`,
                        counts.needs_reassessment &&
                          `${counts.needs_reassessment} changed since checked`,
                        counts.rejected && `${counts.rejected} rejected`,
                        counts.unverified &&
                          `${counts.unverified} not yet checked`,
                      ]
                        .filter(Boolean)
                        .join(' · ')}
                    </p>
                  </>
                )}
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => go('skills')}
                >
                  Open verification
                </Button>
              </div>
            </DataCard>
          )}

          {indicators.length > 0 && (
            <DataCard
              title="Placement readiness"
              description="What is still open. Not a score."
            >
              <ul className="divide-y divide-border text-sm">
                {indicators.map((i) => (
                  <li key={i.key} className="flex items-start gap-2 p-3">
                    {i.done ? (
                      <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" />
                    ) : (
                      <Circle className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                    )}
                    <div className="min-w-0 flex-1">
                      <p className={i.done ? '' : 'font-medium'}>{i.label}</p>
                      {!i.done && i.hint && (
                        <p className="text-xs break-words text-muted-foreground">
                          {i.hint}
                        </p>
                      )}
                    </div>
                    {!i.done && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => go(i.tab)}
                      >
                        Fix
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
            </DataCard>
          )}

          {!canProfile && (
            <EmptyState
              title="CV details hidden"
              hint="Your role cannot view skills and readiness. Ask an administrator if you need access."
            />
          )}
          {enrolment && (
            <DataCard
              title="Project"
              toolbar={
                <Button size="sm" variant="ghost" onClick={() => go('account')}>
                  Details
                </Button>
              }
            >
              <div className="space-y-1 p-5 text-sm">
                <p className="font-medium break-words">
                  {[enrolment.project, enrolment.cohort]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
                {(enrolment.course || enrolment.institution) && (
                  <p className="break-words text-muted-foreground">
                    {[enrolment.course, enrolment.institution]
                      .filter(Boolean)
                      .join(', ')}
                  </p>
                )}
                <StatusBadge status={enrolment.status} />
              </div>
            </DataCard>
          )}
        </div>
      </div>
    </div>
  );
}
