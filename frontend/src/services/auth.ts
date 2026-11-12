import { db, emitDbChange, type Session } from '@/mocks/db'
import type { User } from '@/types'
import { mockDelay } from './mockApi'
import { EMAIL_PATTERN, passwordProblems, ValidationError } from './settings'

/**
 * MOCK authentication — same shape as the Phase 3 API so the pages won't change:
 *   POST /auth/login     { email, password }            → { access_token, refresh_token, user }
 *   POST /auth/register  { full_name, email, password } → 201 { user } (then log in)
 *   POST /auth/logout    { refresh_token }               → 204
 *   POST /auth/forgot-password { email }                 → 202 (always — see below)
 *
 * WHAT A JWT IS: three base64url parts joined by dots — header.payload.signature.
 *   header  {"alg":"HS256","typ":"JWT"}         which algorithm signed it
 *   payload {"sub":1,"email":…,"exp":…}         who you are + when it expires (readable by anyone!)
 *   signature                                    HMAC of header+payload with a SERVER-ONLY secret
 * The server trusts the token only if the signature matches, so a user can't edit their own id.
 * Our mock token has no real signature (alg "none") — the browser must never be trusted to sign.
 *
 * WHERE TOKENS LIVE (security trade-off, decided in Phase 7):
 *   Phase 1 keeps the session in localStorage/sessionStorage — simple, but readable by any script
 *   on the page if an XSS bug ever existed. Phase 7 plan: short-lived access token in memory +
 *   refresh token in an httpOnly cookie (JavaScript can't read it at all).
 */

const STORAGE_KEY = 'clausewise-session'
const HOURS = 3_600_000
const SESSION_HOURS = 8 // normal session
const REMEMBER_DAYS = 30 // "Remember me"

const b64url = (obj: object) => btoa(JSON.stringify(obj)).replace(/=+$/, '').replace(/\+/g, '-').replace(/\//g, '_')

function makeToken(user: User, expiresAt: number) {
  const header = { alg: 'none', typ: 'JWT' }
  const payload = { sub: user.id, email: user.email, name: user.fullName, iat: Math.floor(Date.now() / 1000), exp: Math.floor(expiresAt / 1000) }
  return `${b64url(header)}.${b64url(payload)}.mock-unsigned`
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

function storage(remember: boolean): Storage | null {
  try {
    return remember ? window.localStorage : window.sessionStorage
  } catch {
    return null // storage blocked (private mode) → session lives only in memory
  }
}

function persist(session: Session | null) {
  for (const remember of [true, false]) storage(remember)?.removeItem(STORAGE_KEY)
  if (session) storage(session.remember)?.setItem(STORAGE_KEY, JSON.stringify(session))
}

function startSession(user: User, remember: boolean): Session {
  lastSignOutReason = null
  const expiresAt = Date.now() + (remember ? REMEMBER_DAYS * 24 : SESSION_HOURS) * HOURS
  const session: Session = { token: makeToken(user, expiresAt), user, expiresAt, remember }
  db.session = session
  db.user = { ...user }
  persist(session)
  emitDbChange()
  return session
}

/** Call once at startup (main.tsx): restore a saved session if it hasn't expired. */
export function restoreSession() {
  for (const remember of [true, false]) {
    const raw = storage(remember)?.getItem(STORAGE_KEY)
    if (!raw) continue
    try {
      const s = JSON.parse(raw) as Session
      if (s.expiresAt > Date.now() && s.user?.email) {
        db.session = s
        db.user = { ...s.user }
        // Mock accounts reset on reload (passwords are never stored in the browser), so re-create the
        // account with a RANDOM password nobody knows — never an empty string, which someone could "match".
        // This restored user stays signed in, but can't sign in again by password until the backend exists.
        if (!db.accounts.some((a) => a.email === s.user.email)) db.accounts.push({ ...s.user, password: crypto.randomUUID() })
        return
      }
    } catch {
      /* corrupt value → ignore */
    }
    storage(remember)?.removeItem(STORAGE_KEY)
  }
}

// ---------- login with brute-force protection ----------

const MAX_ATTEMPTS = 5
const LOCK_MS = 30_000
const attempts = new Map<string, { count: number; lockedUntil: number }>()

export class LockedError extends Error {
  secondsLeft: number
  constructor(secondsLeft: number) {
    super(`Too many attempts. Try again in ${secondsLeft} seconds.`)
    this.name = 'LockedError'
    this.secondsLeft = secondsLeft
  }
}

export async function login(emailRaw: string, password: string, remember: boolean): Promise<Session> {
  await mockDelay(600)
  const email = emailRaw.trim().toLowerCase()
  const a = attempts.get(email)
  if (a && a.lockedUntil > Date.now()) throw new LockedError(Math.ceil((a.lockedUntil - Date.now()) / 1000))

  const account = db.accounts.find((x) => x.email === email)
  if (!account || account.password !== password) {
    const count = (a?.count ?? 0) + 1
    attempts.set(email, { count, lockedUntil: count >= MAX_ATTEMPTS ? Date.now() + LOCK_MS : 0 })
    if (count >= MAX_ATTEMPTS) throw new LockedError(LOCK_MS / 1000)
    // ONE generic message for "no such email" and "wrong password", so attackers can't
    // discover which emails have accounts ("account enumeration").
    throw new ValidationError('form', 'Email or password is incorrect.')
  }
  attempts.delete(email)
  const { password: _pw, ...user } = account // never put the password into the session
  return startSession(user, remember)
}

export async function register(input: { fullName: string; email: string; password: string }): Promise<Session> {
  await mockDelay(700)
  const email = input.email.trim().toLowerCase()
  if (input.fullName.trim().length < 2) throw new ValidationError('fullName', 'Enter your full name.')
  if (!EMAIL_PATTERN.test(email)) throw new ValidationError('email', 'Enter a valid email address.')
  if (passwordProblems(input.password).length) throw new ValidationError('password', 'The password is too weak.')
  // On sign-up we can't hide that an email exists (the user must be told) — the API returns 409.
  if (db.accounts.some((a) => a.email === email)) throw new ValidationError('email', 'An account with this email already exists. Sign in instead?')
  const user: User = { id: Math.max(0, ...db.accounts.map((a) => a.id)) + 1, fullName: input.fullName.trim(), email }
  db.accounts.push({ ...user, password: input.password })
  return startSession(user, false)
}

/**
 * Why the last session ended. RequireAuth reads it: after an explicit sign-out the login page starts
 * fresh; after an expiry it remembers where you were. (One redirect, decided in one place —
 * calling navigate() here as well raced with RequireAuth's own redirect.)
 */
export let lastSignOutReason: 'user' | 'expired' | null = null

export function logout(reason: 'user' | 'expired' = 'user') {
  lastSignOutReason = reason
  db.session = null
  persist(null)
  emitDbChange()
}

/** Always "succeeds", whether or not the email exists — again to avoid account enumeration. */
export async function requestPasswordReset(email: string): Promise<void> {
  await mockDelay(600)
  if (!EMAIL_PATTERN.test(email.trim())) throw new ValidationError('email', 'Enter a valid email address.')
}

/** Keep the stored session in step when the profile changes (Settings → Profile). */
export function updateSessionUser(user: User) {
  if (!db.session) return
  db.session = { ...db.session, user: { ...user } }
  persist(db.session)
}

export function currentAccount() {
  return db.accounts.find((a) => a.email === db.user.email) ?? null
}
