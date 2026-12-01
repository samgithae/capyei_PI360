import { useMyCv } from '@/pages/participants/cv/cv-completion';
import { CvProfile } from '@/pages/participants/cv/cv-profile';
import type { CvProfileData } from '@/pages/participants/cv/cv-types';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Helmet } from 'react-helmet-async';
import { useSearchParams } from 'react-router';
import { api, ApiError, post } from '@/lib/api';
import { Button } from '@/components/ui/button';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { DataCard } from '@/components/data-card';
import { PageHeader } from '@/components/shared/page-header';
import { ErrorState, LoadingState } from '@/components/states';
import { MyDetailsCard, type MyDetails } from './my-details';
import { MyDisabilityCard } from './my-disability';
import { MyOverview, type MyTab } from './my-overview';
import { SignupStatus, type Signup } from './signup-status';

interface Me {
  name: string;
  consent: { version: string; text: string; given: boolean };
  details?: MyDetails;
  profile?: CvProfileData;
  signup?: Signup | null;
}

const TABS: { id: MyTab; label: string }[] = [
  { id: 'overview', label: 'Overview' },
  { id: 'cv', label: 'My CV' },
  { id: 'details', label: 'My details' },
];

/**
 * A youth's own page. The consent notice comes first; after that, three tabs: an overview of
 * where they stand, their CV (view, edit, download) and their personal details. The tab lives
 * in the address (`?tab=`) so a link or a refresh lands on the same one.
 */
export function PortalPage() {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ['youth-me'],
    queryFn: () => api<Me>('/youth/me'),
    retry: false,
  });
  const agree = useMutation({
    mutationFn: (version: string) => post('/youth/consent', { version }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['youth-me'] });
      void qc.invalidateQueries({ queryKey: ['participant-profile', 'self'] });
    },
  });

  const given = q.data?.consent.given === true;
  const cv = useMyCv(given);
  const [params, setParams] = useSearchParams();
  // "Complete my CV" arrives as ?cv=edit; the editor lives on the CV tab.
  const asked = params.get('cv') === 'edit' ? 'cv' : params.get('tab');
  const tab: MyTab = TABS.some((t) => t.id === asked)
    ? (asked as MyTab)
    : 'overview';
  const go = (next: string, edit = false) =>
    setParams(
      (old) => {
        const n = new URLSearchParams(old);
        if (next === 'overview') n.delete('tab');
        else n.set('tab', next);
        if (edit) n.set('cv', 'edit');
        return n;
      },
      { replace: true },
    );

  if (q.isLoading) return <LoadingState />;
  if (q.isError || !q.data)
    return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  const me = q.data;

  return (
    <div className="container-fluid space-y-5">
      <Helmet>
        <title>My profile</title>
      </Helmet>
      <PageHeader
        crumbs={[{ label: 'My profile' }]}
        title={`Hello, ${me.name}`}
      />
      {!me.consent.given ? (
        <DataCard title="Before you start">
          <div className="space-y-3 p-5 text-sm">
            <p>{me.consent.text}</p>
            <Button
              disabled={agree.isPending}
              onClick={() => agree.mutate(me.consent.version)}
            >
              I understand and agree
            </Button>
            {agree.error && (
              <p role="alert" className="text-destructive">
                {agree.error instanceof ApiError
                  ? agree.error.message
                  : 'Could not save.'}
              </p>
            )}
          </div>
        </DataCard>
      ) : (
        <>
          {me.signup && (
            <SignupStatus signup={me.signup} cv={cv.data} onProfilePage />
          )}
          <Tabs value={tab} onValueChange={go} className="space-y-5">
            <div className="overflow-x-auto">
              <TabsList
                variant="line"
                className="w-max min-w-full flex-nowrap"
                aria-label="My profile sections"
              >
                {TABS.map((t) => (
                  <TabsTrigger
                    key={t.id}
                    value={t.id}
                    className="whitespace-nowrap"
                  >
                    {t.label}
                  </TabsTrigger>
                ))}
              </TabsList>
            </div>
            <TabsContent value="overview">
              <MyOverview
                cv={cv.data}
                profile={me.profile}
                go={go}
                openEditor={() => go('cv', true)}
              />
            </TabsContent>
            <TabsContent value="cv">
              <CvProfile id="me" self />
            </TabsContent>
            <TabsContent value="details" className="space-y-5">
              {me.details && (
                <MyDetailsCard
                  key={JSON.stringify(me.details)}
                  details={me.details}
                />
              )}
              <MyDisabilityCard />
            </TabsContent>
          </Tabs>
        </>
      )}
    </div>
  );
}
