import { db, emitDbChange } from '@/mocks/db'
import type { UserSettings } from '@/types'
import { currentAccount, updateSessionUser } from './auth'
import { mockDelay } from './mockApi'

/**
 * Settings service — mirrors:
 *   PATCH  /users/me                     updateProfile
 *   POST   /users/me/change-password     changePassword
 *   GET/PATCH /users/me/settings         getSettings / updateSettings
 *   GET    /users/me/export              exportMyData
 *   DELETE /users/me                     requestAccountDeletion
 */

/** Thrown for problems the user can fix (wrong password, email taken…). The message is shown as-is. */
export class ValidationError extends Error {
  // Declared explicitly: `constructor(public field…)` (a "parameter property") is TypeScript-only syntax,
  // which this project disallows (erasableSyntaxOnly) so the code stays plain JavaScript once types are removed.
  field: string
  constructor(field: string, message: string) {
    super(message)
    this.name = 'ValidationError'
    this.field = field
  }
}

export const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/

export async function updateProfile(input: { fullName: string; email: string; organization: string }): Promise<void> {
  await mockDelay(500)
  const email = input.email.trim().toLowerCase() // emails are stored lowercase (docs/database-design.md)
  if (!EMAIL_PATTERN.test(email)) throw new ValidationError('email', 'Enter a valid email address.')
  if (email !== db.user.email && db.accounts.some((a) => a.email === email)) throw new ValidationError('email', 'This email is already used by another account.')
  const before = db.user.email
  db.user = { ...db.user, fullName: input.fullName.trim(), email, organization: input.organization.trim() || undefined } // new object → subscribers update
  const account = db.accounts.find((a) => a.email === before)
  if (account) Object.assign(account, { fullName: db.user.fullName, email, organization: db.user.organization })
  updateSessionUser(db.user) // so a page reload keeps the new name
  emitDbChange()
}

/** Same rules the backend will enforce (FR-1.2): at least 8 characters with a letter and a number. */
export function passwordProblems(pw: string): string[] {
  const problems: string[] = []
  if (pw.length < 8) problems.push('at least 8 characters')
  if (!/[A-Za-z]/.test(pw)) problems.push('a letter')
  if (!/\d/.test(pw)) problems.push('a number')
  return problems
}

export async function changePassword(current: string, next: string): Promise<void> {
  await mockDelay(600)
  // Mock comparison only. The real server compares bcrypt hashes and rate-limits attempts.
  const account = currentAccount()
  if (!account || current !== account.password) throw new ValidationError('current', 'Your current password is incorrect.')
  if (passwordProblems(next).length) throw new ValidationError('next', 'The new password is too weak.')
  if (next === current) throw new ValidationError('next', 'Choose a password different from your current one.')
  account.password = next
}

export async function getSettings(): Promise<UserSettings> {
  await mockDelay(250)
  return structuredClone(db.settings)
}

export async function updateSettings(patch: { notifications?: Partial<UserSettings['notifications']>; ai?: Partial<UserSettings['ai']> }): Promise<UserSettings> {
  await mockDelay(250)
  db.settings = {
    notifications: { ...db.settings.notifications, ...patch.notifications },
    ai: { ...db.settings.ai, ...patch.ai },
  }
  emitDbChange() // e.g. "In-app alerts" changes the sidebar badge and the bell right away
  return structuredClone(db.settings)
}

/** Everything the user owns, as JSON (data portability — part of the privacy requirement NFR-12). */
export async function exportMyData(): Promise<string> {
  await mockDelay(700)
  const data = {
    exportedAt: new Date().toISOString(),
    user: db.user,
    settings: db.settings,
    contracts: db.contracts,
    reminders: db.reminders,
    chatSessions: db.chatSessions ?? [],
    reports: (db.reports ?? []).map(({ content: _c, ...r }) => r),
  }
  return JSON.stringify(data, null, 2)
}

export interface LoginSession {
  id: string
  device: string
  location: string
  lastActive: string
  current: boolean
}

let sessions: LoginSession[] = [
  { id: 's1', device: 'Chrome on macOS', location: 'Bengaluru, IN', lastActive: new Date().toISOString(), current: true },
  { id: 's2', device: 'Safari on iPhone', location: 'Bengaluru, IN', lastActive: new Date(Date.now() - 26 * 3_600_000).toISOString(), current: false },
  { id: 's3', device: 'Edge on Windows', location: 'Mumbai, IN', lastActive: new Date(Date.now() - 9 * 86_400_000).toISOString(), current: false },
]

/** Phase 3: rows of the `refresh_tokens` table that aren't revoked. */
export async function listLoginSessions(): Promise<LoginSession[]> {
  await mockDelay(250)
  return sessions.map((s) => ({ ...s }))
}

/** Phase 3: revoke every refresh token except the current one. */
export async function signOutOtherSessions(): Promise<number> {
  await mockDelay(400)
  const n = sessions.filter((s) => !s.current).length
  sessions = sessions.filter((s) => s.current)
  return n
}

export async function requestAccountDeletion(confirmEmail: string): Promise<void> {
  await mockDelay(600)
  if (confirmEmail.trim().toLowerCase() !== db.user.email) throw new ValidationError('confirm', "That doesn't match your account email.")
  // Mock: nothing is deleted. Phase 3: DELETE /users/me removes files, rows, and vectors (cascades).
}
