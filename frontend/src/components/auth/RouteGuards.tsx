import { useEffect, type ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import toast from 'react-hot-toast'
import { useSession } from '@/hooks/useSession'
import { lastSignOutReason, logout } from '@/services/auth'

/**
 * Wraps every page that needs a signed-in user.
 * - Signed out → redirect to /login, remembering where you were going (`state.from`),
 *   so after signing in you land back on that page instead of the dashboard.
 * - Signs you out automatically when the session expires while the app is open.
 * NOTE: this only protects the *screens*. Real protection is the backend refusing requests
 * without a valid token (401) — a user can always bypass frontend code.
 */
export function RequireAuth({ children }: { children: ReactNode }) {
  const session = useSession()
  const location = useLocation()

  useEffect(() => {
    if (!session) return
    const ms = session.expiresAt - Date.now()
    // setTimeout can't wait longer than ~24.8 days; longer sessions are re-checked on the next load.
    if (ms > 2 ** 31 - 1) return
    const timer = setTimeout(() => {
      logout('expired')
      toast('Your session expired. Please sign in again.', { icon: '🔒' })
    }, Math.max(0, ms))
    return () => clearTimeout(timer)
  }, [session])

  // Explicit sign-out → fresh login page. Otherwise (expired, or a bookmarked link) → come back here after signing in.
  if (!session) return <Navigate to="/login" replace state={lastSignOutReason === 'user' ? null : { from: location.pathname + location.search }} />
  return children
}

/**
 * Login/Register: a signed-in user is sent into the app — to the page they originally wanted
 * (`state.from`, set by RequireAuth) or the dashboard.
 * The redirect lives HERE, not in the login form: the moment login() stores the session, this
 * component re-renders and redirects. If the form also navigated, the two would race.
 */
export function PublicOnly({ children }: { children: ReactNode }) {
  const session = useSession()
  const location = useLocation()
  const from = (location.state as { from?: string } | null)?.from
  // Only follow in-app paths (never "//evil.com" or full URLs) — prevents open-redirect tricks.
  const target = from && from.startsWith('/') && !from.startsWith('//') ? from : '/dashboard'
  if (session) return <Navigate to={target} replace />
  return children
}
