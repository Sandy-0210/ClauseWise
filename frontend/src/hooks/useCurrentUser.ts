import { useSyncExternalStore } from 'react'
import { getSession, subscribeSession } from '@/services/auth'
import type { User } from '@/types'

/** Shown for the one render between signing out and leaving the page, so nothing crashes on a missing user. */
const NOBODY: User = { id: 0, fullName: '', email: '' }

/**
 * The signed-in user, kept live: when Settings saves a new name, the top bar, greeting and reports update at once.
 * It comes from the API (login, or the refresh at start-up) and is replaced — never changed in place — on every
 * update, because React compares snapshots with Object.is.
 */
export function useCurrentUser(): User {
  return useSyncExternalStore(subscribeSession, () => getSession()?.user ?? NOBODY)
}
