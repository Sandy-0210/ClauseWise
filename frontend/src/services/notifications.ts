import { daysUntil, formatDueIn, formatRelativeTime } from '@/lib/format'
import { api } from './api'
import { getSession } from './auth'
import { emitChange } from './changes'
import { getDashboard } from './dashboard'

/**
 * Notifications for the bell in the top bar (FR-8.4 in-app alerts) — step 7.3, on the real API.
 *
 * There is no notifications table: the bell is built from data the API already has, in ONE request (`GET /dashboard`):
 * reminders that are overdue or due within 7 days, plus the latest finished analyses. Nothing is invented.
 * Which ones you've read is remembered in this browser (localStorage, per user): reading a notification on your phone
 * doesn't mark it read on your laptop. A `notifications` table with `read_at` would fix that later if needed.
 */
export interface AppNotification {
  /** Stable id. A reminder's id includes its due date, so a snoozed reminder notifies again. */
  id: string
  title: string
  detail: string
  href: string
  tone: 'danger' | 'warning' | 'info'
  unread: boolean
}

const MAX_ACTIVITY = 3
const MAX_REMEMBERED = 300

function storageKey(): string | null {
  const user = getSession()?.user
  return user ? `clausewise-read-notifications-${user.id}` : null
}

function readIds(): Set<string> {
  const key = storageKey()
  try {
    return new Set(key ? (JSON.parse(localStorage.getItem(key) ?? '[]') as string[]) : [])
  } catch {
    return new Set() // storage blocked or a corrupt value: everything shows as unread, which is safe
  }
}

export async function loadNotifications(): Promise<AppNotification[]> {
  const d = await getDashboard()
  const reminders = d.upcomingDeadlines
    .filter((r) => r.status === 'pending' && daysUntil(r.dueDate) <= 7)
    .map((r) => ({
      id: `rem-${r.id}-${r.dueDate}`,
      title: r.title,
      detail: [formatDueIn(r.dueDate), r.contractTitle].filter(Boolean).join(' · '),
      href: r.contractId ? `/contracts/${r.contractId}?tab=timeline` : '/reminders',
      tone: daysUntil(r.dueDate) < 0 ? ('danger' as const) : ('warning' as const),
    }))
  const activity = d.recentActivity
    .filter((a) => a.action === 'analyzed' || a.action === 'risk_found')
    .slice(0, MAX_ACTIVITY)
    .map((a) => ({
      id: `act-${a.id}`,
      title: a.message,
      detail: formatRelativeTime(a.createdAt),
      href: a.contractId ? `/contracts/${a.contractId}${a.action === 'risk_found' ? '?tab=risks' : ''}` : '/dashboard',
      tone: a.action === 'risk_found' ? ('danger' as const) : ('info' as const),
    }))
  const read = readIds()
  return [...reminders, ...activity].map((n) => ({ ...n, unread: !read.has(n.id) }))
}

export function markNotificationsRead(ids: string[]) {
  const key = storageKey()
  if (!key) return
  const all = [...readIds(), ...ids]
  try {
    localStorage.setItem(key, JSON.stringify([...new Set(all)].slice(-MAX_REMEMBERED)))
  } catch {
    /* storage blocked: they stay unread after a reload */
  }
  emitChange('notifications')
}

/** The Settings → Notifications → "In-app alerts" switch. Off = no red dots or badges. */
export async function loadInAppAlerts(): Promise<boolean> {
  const s = await api.get<{ notifications: { in_app_alerts: boolean } }>('/users/me/settings')
  return s.notifications.in_app_alerts
}
