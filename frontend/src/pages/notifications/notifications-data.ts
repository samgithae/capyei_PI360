import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, post } from '@/lib/api';

export interface NotificationPreferences {
  groups: { code: string; label: string; on: boolean }[];
  digest_email: boolean;
}

export interface NotificationItem {
  id: number;
  kind: string;
  title: string;
  link: string;
  urgent: boolean;
  created_at: string;
  read: boolean;
}
export interface NotificationSummary {
  unread: number;
  items: NotificationItem[];
}

const KEY = ['notifications'];

/** The bell polls once a minute; no websockets. */
export function useNotifications(enabled = true) {
  return useQuery({
    queryKey: KEY,
    queryFn: () => api<NotificationSummary>('/notifications'),
    enabled,
    refetchInterval: 60_000,
  });
}

export function useMarkRead() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (ids?: number[]) =>
      post('/notifications/read', ids ? { ids } : {}),
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY }),
  });
}

/** "5 min ago", "2 h ago", "3 d ago". */
export function ago(iso: string, now = Date.now()): string {
  const m = Math.max(0, Math.round((now - new Date(iso).getTime()) / 60_000));
  if (m < 1) return 'just now';
  if (m < 60) return `${m} min ago`;
  if (m < 1440) return `${Math.round(m / 60)} h ago`;
  return `${Math.round(m / 1440)} d ago`;
}

export function usePreferences() {
  return useQuery({
    queryKey: ['notification-preferences'],
    queryFn: () => api<NotificationPreferences>('/notifications/preferences'),
  });
}

export function useSavePreferences() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (p: { muted_groups?: string[]; digest_email?: boolean }) =>
      api<NotificationPreferences>('/notifications/preferences', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(p),
      }),
    onSuccess: (data) => qc.setQueryData(['notification-preferences'], data),
  });
}
