import { useSyncExternalStore } from 'react'
import { db, onDbChange, type Session } from '@/mocks/db'

/** The current sign-in session (null = signed out). Live, like the reminders badge. Phase 7: AuthContext + /auth/me. */
export function useSession(): Session | null {
  return useSyncExternalStore(onDbChange, () => db.session)
}
