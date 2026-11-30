import { Bell } from 'lucide-react';
import { Link, useNavigate } from 'react-router';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import {
  ago,
  useMarkRead,
  useNotifications,
  type NotificationItem,
} from './notifications-data';

/** The staff bell: unread count, the latest items, and a way into the full list. */
export function NotificationBell() {
  const { data } = useNotifications();
  const mark = useMarkRead();
  const navigate = useNavigate();
  const unread = data?.unread ?? 0;
  const open = (n: NotificationItem) => {
    if (!n.read) mark.mutate([n.id]);
    navigate(n.link);
  };
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          mode="icon"
          className="relative min-h-11 min-w-11"
          aria-label={
            unread ? `Notifications, ${unread} unread` : 'Notifications'
          }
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
      <DropdownMenuContent align="end" className="w-80">
        <DropdownMenuLabel className="flex items-center justify-between">
          <span>Notifications</span>
          {unread > 0 && (
            <button
              type="button"
              className="text-xs font-normal text-primary hover:underline"
              onClick={() => mark.mutate(undefined)}
            >
              Mark all read
            </button>
          )}
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        {data?.items.length ? (
          data.items.slice(0, 8).map((n) => (
            <DropdownMenuItem
              key={n.id}
              onSelect={() => open(n)}
              className="flex-col items-start gap-0.5"
            >
              <span
                className={n.read ? 'text-muted-foreground' : 'font-medium'}
              >
                {n.urgent && <span className="text-destructive">Urgent: </span>}
                {n.title}
              </span>
              <span className="text-xs text-muted-foreground">
                {ago(n.created_at)}
              </span>
            </DropdownMenuItem>
          ))
        ) : (
          <div className="px-3 py-6 text-center text-sm text-muted-foreground">
            Nothing needs you right now.
          </div>
        )}
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link to="/notifications">See all notifications</Link>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
