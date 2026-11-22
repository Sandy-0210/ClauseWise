import { useSyncExternalStore } from 'react'
import { getSession, subscribeSession, type Session } from '@/services/auth'

/** The current sign-in session (null = signed out). Live: every component re-renders when you sign in or out. */
export function useSession(): Session | null {
  return useSyncExternalStore(subscribeSession, getSession)
}
