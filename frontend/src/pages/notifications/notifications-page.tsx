import { Helmet } from 'react-helmet-async';
import { Link } from 'react-router';
import { Button } from '@/components/ui/button';
import { Switch } from '@/components/ui/switch';
import { PageHeader } from '@/components/shared/page-header';
import {
  ago,
  useMarkRead,
  useNotifications,
  usePreferences,
  useSavePreferences,
} from './notifications-data';

function Preferences() {
  const { data } = usePreferences();
  const save = useSavePreferences();
  if (!data) return null;
  const muted = data.groups.filter((g) => !g.on).map((g) => g.code);
  const toggle = (code: string, on: boolean) =>
    save.mutate({
      muted_groups: on ? muted.filter((c) => c !== code) : [...muted, code],
    });
  return (
    <section className="space-y-3 rounded-lg border bg-card p-4">
      <h2 className="text-base font-medium">What you are told about</h2>
      <p className="text-sm text-muted-foreground">
        Switch off what you do not need. Security alerts and urgent items always
        reach you.
      </p>
      <ul className="space-y-2">
        {data.groups.map((g) => (
          <li key={g.code} className="flex items-center justify-between gap-3">
            <label htmlFor={`pref-${g.code}`} className="text-sm">
              {g.label}
            </label>
            <Switch
              id={`pref-${g.code}`}
              checked={g.on}
              onCheckedChange={(v) => toggle(g.code, v)}
            />
          </li>
        ))}
        <li className="flex items-center justify-between gap-3 border-t pt-2">
          <label htmlFor="pref-digest" className="text-sm">
            E-mail me the weekday summary at 06:00
          </label>
          <Switch
            id="pref-digest"
            checked={data.digest_email}
            onCheckedChange={(v) => save.mutate({ digest_email: v })}
          />
        </li>
      </ul>
    </section>
  );
}

export function NotificationsPage() {
  const { data, isLoading } = useNotifications();
  const mark = useMarkRead();
  return (
    <div className="container-fluid space-y-4">
      <Helmet>
        <title>Notifications</title>
      </Helmet>
      <PageHeader
        crumbs={[{ label: 'Home', to: '/' }, { label: 'Notifications' }]}
        title="Notifications"
        description="Things that need a person. Kept for 30 days."
        actions={
          data?.unread ? (
            <Button variant="outline" onClick={() => mark.mutate(undefined)}>
              Mark all read
            </Button>
          ) : undefined
        }
      />
      {isLoading ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : !data?.items.length ? (
        <p className="text-sm text-muted-foreground">
          Nothing needs you right now.
        </p>
      ) : (
        <ul className="divide-y rounded-lg border bg-card">
          {data.items.map((n) => (
            <li key={n.id} className="flex items-center gap-3 p-3">
              <span
                aria-hidden
                className={`size-2 shrink-0 rounded-full ${n.read ? 'bg-transparent' : 'bg-primary'}`}
              />
              <Link
                to={n.link}
                onClick={() => !n.read && mark.mutate([n.id])}
                className="flex-1 text-sm hover:underline"
              >
                <span
                  className={n.read ? 'text-muted-foreground' : 'font-medium'}
                >
                  {n.urgent && (
                    <span className="text-destructive">Urgent: </span>
                  )}
                  {n.title}
                </span>
              </Link>
              <span className="text-xs text-muted-foreground">
                {ago(n.created_at)}
              </span>
            </li>
          ))}
        </ul>
      )}
      <Preferences />
    </div>
  );
}
