import { useState } from 'react';
import { ago } from '@/pages/notifications/notifications-data';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bell } from 'lucide-react';
import { Link, useNavigate } from 'react-router';
import { api, post } from '@/lib/api';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import type { Notices } from './journey';

/** The youth's own updates, shared by the bell and the dashboard. */
export function useYouthNotices(enabled = true) {
  return useQuery({
    queryKey: ['youth-notices'],
    queryFn: () => api<Notices>('/youth/notices'),
    enabled,
    retry: false,
    // Check for news every minute, but stop asking once refused (no consent yet).
    refetchInterval: (q) => (q.state.status === 'error' ? false : 60_000),
  });
}

export function useMarkNoticesSeen() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => post<Notices>('/youth/notices'),
    onSuccess: (n) => qc.setQueryData(['youth-notices'], n),
  });
}

/**
 * The youth's bell: how many updates are new, the latest ones, each opening the page it is about.
 * Opening it marks them read, but what was new stays highlighted until it closes. Before the youth
 * has agreed to the notice the server refuses, and the bell stays hidden.
 */
export function YouthNotificationBell() {
  const { data, isError } = useYouthNotices();
  const seen = useMarkNoticesSeen();
  const navigate = useNavigate();
  // What the list looked like when it was opened, so marking read does not un-highlight it.
  const [shown, setShown] = useState<Notices | null>(null);
  if (isError || !data) return null;
  const unread = data.unread;
  const list = shown ?? data;

  const onOpenChange = (open: boolean) => {
    if (open) {
      setShown(data);
      if (unread > 0) seen.mutate();
    } else setShown(null);
  };

  return (
    <DropdownMenu onOpenChange={onOpenChange}>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          mode="icon"
          className="relative min-h-11 min-w-11"
          aria-label={unread ? `Updates, ${unread} new` : 'Updates'}
        >
          <Bell className="size-5" />
          {unread > 0 && (
            <span
              data-testid="bell-count"
              className="absolute end-1 top-1 flex min-w-4 items-center justify-center rounded-full bg-destructive px-1 text-[10px] font-semibold leading-4 text-white"
            >
              {unread > 99 ? '99+' : unread}
            </span>
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent
        align="end"
        className="w-80 max-w-[calc(100vw-1rem)]"
      >
        <DropdownMenuLabel>My updates</DropdownMenuLabel>
        <DropdownMenuSeparator />
        {list.items.length ? (
          list.items.slice(0, 8).map((n, i) => (
            <DropdownMenuItem
              key={`${n.kind}-${n.at}-${i}`}
              onSelect={() => navigate(n.link)}
              className="flex-col items-start gap-0.5 whitespace-normal"
            >
              <span
                className={cn(n.new ? 'font-medium' : 'text-muted-foreground')}
              >
                {n.new && (
                  <span className="me-1.5 inline-block size-2 rounded-full bg-primary align-middle" />
                )}
                {n.text}
              </span>
              <span className="text-xs text-muted-foreground">{ago(n.at)}</span>
            </DropdownMenuItem>
          ))
        ) : (
          <div className="px-3 py-6 text-center text-sm text-muted-foreground">
            No updates yet. You will see here when your registration is
            confirmed, when you are referred and how each referral goes.
          </div>
        )}
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link to="/me">See all on my dashboard</Link>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
