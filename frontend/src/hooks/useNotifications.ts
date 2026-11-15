import { useLive } from '@/hooks/useLive'
import { loadInAppAlerts, loadNotifications, type AppNotification } from '@/services/notifications'

const NONE: AppNotification[] = []

/** Live notification list for the top bar: reloads when reminders, contracts or read-state change (and every 5 min). */
export function useNotifications(): AppNotification[] {
  return useLive(loadNotifications, ['notifications'], NONE)
}

/** Live value of Settings → "In-app alerts" (controls the bell dot and the sidebar badge). Off until known. */
export function useInAppAlerts(): boolean {
  return useLive(loadInAppAlerts, ['settings'], false)
}
