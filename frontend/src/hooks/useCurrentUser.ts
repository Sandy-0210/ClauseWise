import { useSyncExternalStore } from 'react'
import { db, onDbChange } from '@/mocks/db'
import type { User } from '@/types'

/**
 * The logged-in user, kept live: when Settings saves a new name, the top bar, greeting and
 * reports update immediately. Same pattern as the Reminders badge (useSyncExternalStore).
 * getSnapshot returns db.user, which the settings service REPLACES on every change — React compares
 * snapshots with Object.is, so mutating the same object would go unnoticed.
 * Phase 7: comes from GET /auth/me (held in an AuthContext).
 */
export function useCurrentUser(): User {
  return useSyncExternalStore(onDbChange, () => db.user)
}
