import { cn } from '@/lib/utils';

/**
 * One real count with its label. With `onClick` it is a button (for example "go to the tab
 * that lists these"); `active` marks the tile whose filter is on.
 */
export function StatTile({
  label,
  value,
  onClick,
  active,
  tone = 'default',
}: {
  label: string;
  value: number | string;
  onClick?: () => void;
  /** Only for filter tiles: whether this filter is on (sets aria-pressed). */
  active?: boolean;
  tone?: 'default' | 'success' | 'warning' | 'info' | 'destructive';
}) {
  const colour = {
    default: 'text-foreground',
    success: 'text-success',
    warning: 'text-warning',
    info: 'text-info',
    destructive: 'text-destructive',
  }[tone];
  const body = (
    <>
      <span className={cn('block text-2xl font-semibold', colour)}>
        {value}
      </span>
      <span className="block text-xs text-muted-foreground">{label}</span>
    </>
  );
  const base =
    'min-w-0 rounded-lg border border-border bg-card px-4 py-3 text-start shadow-xs';
  if (!onClick) return <div className={base}>{body}</div>;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cn(
        base,
        'transition-colors hover:border-primary focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
        active && 'border-primary bg-primary/5',
      )}
    >
      {body}
    </button>
  );
}
