import { describe, expect, it } from 'vitest';
import { ago } from './notifications-data';

describe('ago', () => {
  const now = Date.parse('2026-11-30T12:00:00Z');
  it('speaks in minutes, hours and days', () => {
    expect(ago('2026-11-30T11:59:50Z', now)).toBe('just now');
    expect(ago('2026-11-30T11:30:00Z', now)).toBe('30 min ago');
    expect(ago('2026-11-30T09:00:00Z', now)).toBe('3 h ago');
    expect(ago('2026-11-27T12:00:00Z', now)).toBe('3 d ago');
  });
});
