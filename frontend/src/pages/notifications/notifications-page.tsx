import { Helmet } from 'react-helmet-async';
import { Link } from 'react-router';
import { Button } from '@/components/ui/button';
import { PageHeader } from '@/components/shared/page-header';
import { ago, useMarkRead, useNotifications } from './notifications-data';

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
    </div>
  );
}
