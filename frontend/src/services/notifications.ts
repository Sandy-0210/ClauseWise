import { db, emitDbChange } from '@/mocks/db'
import { mockActivity } from '@/mocks/activity'
import { daysUntil, formatDueIn, formatRelativeTime } from '@/lib/format'

/**
 * Notifications for the bell in the top bar (FR-8.4 in-app alerts).
 *
 * Phase 1: built from data the app already has — reminders that are overdue or due within 7 days,
 * plus recent AI results (analysis finished, risks found). Nothing is invented.
 * Phase 7: GET /api/v1/notifications and POST /api/v1/notifications/read return the same shape.
 *
 * Reading is SYNCHRONOUS (no mockDelay) because the top bar reads it through useSyncExternalStore,
 * the same way the sidebar's Reminders badge does.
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
/** Ids the user has marked as read. (Phase 7: a `read_at` column on the notifications table.) */
const readIds = new Set<string>()

function build(): Omit<AppNotification, 'unread'>[] {
  const contractTitle = (id: number | null) => (id === null ? null : (db.contracts.find((c) => c.id === id)?.title ?? null))

  const reminders = db.reminders
    .filter((r) => r.status === 'pending' && daysUntil(r.dueDate) <= 7)
    .sort((a, b) => a.dueDate.localeCompare(b.dueDate))
    .map((r) => {
      const contract = contractTitle(r.contractId)
      return {
        id: `rem-${r.id}-${r.dueDate}`,
        title: r.title,
        detail: [formatDueIn(r.dueDate), contract].filter(Boolean).join(' · '),
        href: r.contractId ? `/contracts/${r.contractId}?tab=timeline` : '/reminders',
        tone: daysUntil(r.dueDate) < 0 ? ('danger' as const) : ('warning' as const),
      }
    })

  const activity = mockActivity
    .filter((a) => (a.action === 'analyzed' || a.action === 'risk_found') && (a.contractId === null || contractTitle(a.contractId) !== null))
    .slice(0, MAX_ACTIVITY)
    .map((a) => ({
      id: `act-${a.id}`,
      title: a.message,
      detail: formatRelativeTime(a.createdAt),
      href: a.contractId ? `/contracts/${a.contractId}${a.action === 'risk_found' ? '?tab=risks' : ''}` : '/dashboard',
      tone: a.action === 'risk_found' ? ('danger' as const) : ('info' as const),
    }))

  return [...reminders, ...activity]
}

// useSyncExternalStore needs the SAME array back while nothing changed (otherwise React re-renders
// forever), so the last result is cached and only replaced when its content differs.
let cacheKey = ''
let cache: AppNotification[] = []

export function getNotifications(): AppNotification[] {
  const list = build().map((n) => ({ ...n, unread: !readIds.has(n.id) }))
  const key = JSON.stringify(list)
  if (key !== cacheKey) {
    cacheKey = key
    cache = list
  }
  return cache
}

export function markNotificationsRead(ids: string[]) {
  ids.forEach((id) => readIds.add(id))
  emitDbChange()
}

/** The Settings → Notifications → "In-app alerts" switch. Off = no red dots or badges. */
export function inAppAlertsEnabled(): boolean {
  return db.settings.notifications.inAppAlerts
}
