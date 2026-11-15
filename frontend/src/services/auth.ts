import { api, ApiError, onSessionEnded, refreshSession, setAccessToken, userFromLastRefresh } from './api'
import { toUser, type ApiUser } from './mappers'
import { ValidationError } from './errors'
import type { User } from '@/types'

/**
 * Step 7.2 — signing in, out and staying signed in, on the real API.
 *
 *   POST /auth/login     { email, password, remember_me, refresh_in_cookie: true } → access token + user
 *   POST /auth/register  { full_name, email, password }  → 201 user (then we sign in)
 *   POST /auth/refresh   (the httpOnly cookie)           → new access token + user
 *   POST /auth/logout    (the httpOnly cookie)           → 204, cookie removed
 *
 * WHERE THINGS LIVE (decision D10): the access token only in memory (services/api.ts), the refresh token only in an
 * httpOnly cookie the browser sends by itself. Nothing about the session is in localStorage any more, so a reload
 * asks the API once (`restoreSession`) and the cookie decides whether you are still signed in.
 *
 * WHAT A JWT IS: three base64url parts joined by dots — header.payload.signature. The payload is readable by anyone
 * (`decodeTokenPayload`), but only the server can make a valid signature, so a user can't change their own id.
 */

/** The signed-in user. (The tokens themselves are never kept in React state.) */
export interface Session {
  user: User
}

let session: Session | null = null
const listeners = new Set<() => void>()

function setSession(next: Session | null) {
  session = next
  listeners.forEach((listener) => listener())
}

export function getSession(): Session | null {
  return session
}

/** For useSyncExternalStore: call `listener` whenever the session changes. */
export function subscribeSession(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** Decode a JWT payload (no verification!) — handy for showing what's inside one. */
export function decodeTokenPayload(token: string): Record<string, unknown> | null {
  try {
    const part = token.split('.')[1]!.replace(/-/g, '+').replace(/_/g, '/')
    return JSON.parse(atob(part))
  } catch {
    return null
  }
}

/**
 * Why the last session ended. RequireAuth and the login page read it: after an explicit sign-out the login page
 * starts fresh; after an expiry it says so and remembers where you were.
 */
export let lastSignOutReason: 'user' | 'expired' | null = null

function endSession(reason: 'user' | 'expired') {
  lastSignOutReason = reason
  setAccessToken(null)
  setSession(null)
}

// The API client calls this when the session can't be renewed (expired, signed out on another device, password
// changed elsewhere). Only meaningful while signed in.
onSessionEnded(() => {
  if (session) endSession('expired')
})

/** Call once at start-up (main.tsx), before the first render: the refresh cookie decides if you're still signed in. */
export async function restoreSession(): Promise<void> {
  if ((await refreshSession()) === 'ok') {
    const user = userFromLastRefresh() as ApiUser | null
    if (user) setSession({ user: toUser(user) })
  }
}

// ---------- sign in / up / out ----------

export class LockedError extends Error {
  secondsLeft: number
  constructor(secondsLeft: number) {
    super(`Too many attempts. Try again in ${secondsLeft} seconds.`)
    this.name = 'LockedError'
    this.secondsLeft = secondsLeft
  }
}

interface TokenResponse {
  access_token: string
  user: ApiUser
}

export async function login(emailRaw: string, password: string, remember: boolean): Promise<Session> {
  try {
    const body = await api.post<TokenResponse>(
      '/auth/login',
      { email: emailRaw.trim(), password, remember_me: remember, refresh_in_cookie: true },
      { noRefresh: true },
    )
    setAccessToken(body.access_token)
    lastSignOutReason = null
    const next = { user: toUser(body.user) }
    setSession(next)
    return next
  } catch (e) {
    if (e instanceof ApiError) {
      // The server counts failures PER EMAIL and locks for 30 s after 5 (the same rule the mock had).
      if (e.code === 'TOO_MANY_ATTEMPTS') {
        const wait = (e.details as { retry_after_seconds?: number } | null)?.retry_after_seconds ?? 30
        throw new LockedError(wait)
      }
      // ONE message for "no such email" and "wrong password" (the API does the same), so nobody can find out
      // which emails have accounts.
      if (e.code === 'INVALID_CREDENTIALS' || e.code === 'VALIDATION_ERROR') throw new ValidationError('form', 'Email or password is incorrect.')
      throw new ValidationError('form', e.message)
    }
    throw e
  }
}

export async function register(input: { fullName: string; email: string; password: string }): Promise<Session> {
  try {
    await api.post('/auth/register', { full_name: input.fullName.trim(), email: input.email.trim(), password: input.password }, { noRefresh: true })
  } catch (e) {
    // On sign-up we can't hide that an email exists (the user must be told): the API answers 409.
    if (e instanceof ApiError && e.code === 'EMAIL_TAKEN') throw new ValidationError('email', 'An account with this email already exists. Sign in instead?')
    throw asValidationError(e)
  }
  return login(input.email, input.password, false)
}

/** Sign out this device: the API revokes the refresh token and deletes the cookie. */
export function logout(reason: 'user' | 'expired' = 'user') {
  void api.post('/auth/logout', undefined, { noRefresh: true }).catch(() => {
    /* offline: the cookie stays until it expires, but this tab is signed out either way */
  })
  endSession(reason)
}

/**
 * There is no password-reset email yet (no mail service in this project). Rather than pretend to send one,
 * the login page says so. Kept as a function so the page doesn't change when email arrives.
 */
export const PASSWORD_RESET_AVAILABLE = false

/** Keep the signed-in user in step when the profile changes (Settings → Profile). */
export function updateSessionUser(user: User) {
  if (session) setSession({ ...session, user: { ...user } })
}

// ---------- helpers ----------

/**
 * Turn an API error into the ValidationError the forms already understand: the first field the API complained about
 * (in the form's own field names, via `fieldNames`), or a whole-form message.
 */
export function asValidationError(e: unknown, fieldNames: Record<string, string> = {}): unknown {
  if (!(e instanceof ApiError)) return e
  const fields = Object.entries(e.fieldErrors())
  if (fields.length) {
    const [field, message] = fields[0]!
    return new ValidationError(fieldNames[field] ?? field, message)
  }
  return new ValidationError('form', e.message)
}
