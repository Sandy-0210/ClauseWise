import { useLive } from '@/hooks/useLive'
import { reminderBadgeCount } from '@/services/reminders'

/** Live count for the sidebar's Reminders badge (overdue + due within 7 days), counted by the API. */
export function useReminderBadge(): number {
  return useLive(reminderBadgeCount, ['reminders'], 0)
}
