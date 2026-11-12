import { useSyncExternalStore } from 'react'
import { onDbChange } from '@/mocks/db'
import { getNotifications, inAppAlertsEnabled } from '@/services/notifications'

/** Live notification list for the top bar; updates when reminders, analyses or read-state change. */
export function useNotifications() {
  return useSyncExternalStore(onDbChange, getNotifications)
}

/** Live value of Settings → "In-app alerts" (controls the bell dot and the sidebar badge). */
export function useInAppAlerts(): boolean {
  return useSyncExternalStore(onDbChange, inAppAlertsEnabled)
}
