import { useSyncExternalStore } from 'react'
import { onDbChange } from '@/mocks/db'
import { urgentReminderCount } from '@/services/reminders'

/**
 * Live count for the sidebar's Reminders badge (overdue + due within 7 days).
 *
 * useSyncExternalStore(subscribe, getSnapshot) is React's built-in way to read data that lives
 * OUTSIDE React (here: the mock database). React calls `subscribe` once, re-reads `getSnapshot`
 * whenever the store says "something changed", and re-renders only if the value differs.
 * getSnapshot must return the same value for unchanged data — a number is perfect for that.
 */
export function useReminderBadge(): number {
  return useSyncExternalStore(onDbChange, urgentReminderCount)
}
