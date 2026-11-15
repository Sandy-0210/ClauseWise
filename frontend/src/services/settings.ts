import { db, emitDbChange } from '@/mocks/db'
import type { UserSettings } from '@/types'
import { api, apiFetch, ApiError } from './api'
import { asValidationError, logout, updateSessionUser } from './auth'
import { emitChange } from './changes'
import { ValidationError } from './errors'
import { toUser, type ApiUser } from './mappers'

/**
 * Step 7.2 — Settings on the real API:
 *   PATCH  /users/me                       updateProfile
 *   POST   /users/me/change-password       changePassword
 *   GET/PATCH /users/me/settings           getSettings / updateSettings
 *   GET    /users/me/sessions              listLoginSessions
 *   POST   /users/me/sessions/revoke-others  signOutOtherSessions
 *   DELETE /users/me/sessions/{id}         signOutSession
 *   GET    /users/me/export                exportMyData
 *   DELETE /users/me                       deleteAccount
 *
 * The checks in the forms (email shape, password rules) are for quick feedback only; the API checks everything again
 * and its answers are turned into the same ValidationError the forms already show.
 */

export { ValidationError } from './errors'

export const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/

// ---------- profile and password ----------

export async function updateProfile(input: { fullName: string; email: string; organization: string }): Promise<void> {
  try {
    const user = await api.patch<ApiUser>('/users/me', {
      full_name: input.fullName.trim(),
      email: input.email.trim(),
      organization: input.organization.trim() || null, // empty clears it
    })
    updateSessionUser(toUser(user)) // the top bar, greeting and reports update at once
  } catch (e) {
    if (e instanceof ApiError && e.code === 'EMAIL_TAKEN') throw new ValidationError('email', 'This email is already used by another account.')
    throw asValidationError(e)
  }
}

/** Same rules the API enforces (FR-1.2): at least 8 characters with a letter and a number. */
export function passwordProblems(pw: string): string[] {
  const problems: string[] = []
  if (pw.length < 8) problems.push('at least 8 characters')
  if (!/[A-Za-z]/.test(pw)) problems.push('a letter')
  if (!/\d/.test(pw)) problems.push('a number')
  return problems
}

/** → how many OTHER devices were signed out (changing the password ends every other session, for safety). */
export async function changePassword(current: string, next: string): Promise<number> {
  try {
    const { revoked } = await api.post<{ revoked: number }>('/users/me/change-password', { current_password: current, new_password: next })
    return revoked
  } catch (e) {
    throw asValidationError(e, { currentPassword: 'current', newPassword: 'next' })
  }
}

// ---------- preferences ----------

interface ApiSettings {
  notifications: { email_reminders: boolean; remind_days_before: number; weekly_digest: boolean; in_app_alerts: boolean }
  ai: { explanation_style: UserSettings['ai']['explanationStyle']; answer_length: UserSettings['ai']['answerLength']; default_scope: UserSettings['ai']['defaultScope'] }
}

function toSettings(s: ApiSettings): UserSettings {
  return {
    notifications: {
      emailReminders: s.notifications.email_reminders,
      remindDaysBefore: s.notifications.remind_days_before as UserSettings['notifications']['remindDaysBefore'],
      weeklyDigest: s.notifications.weekly_digest,
      inAppAlerts: s.notifications.in_app_alerts,
    },
    ai: { explanationStyle: s.ai.explanation_style, answerLength: s.ai.answer_length, defaultScope: s.ai.default_scope },
  }
}

/** Keep only the keys that were given (PATCH changes just those). */
function only<T extends object>(o: T): Partial<T> {
  return Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined)) as Partial<T>
}

/** Until step 7.3 moves the notification bell and Reminders badge to the API, they read "In-app alerts" from the
 *  Phase 1 mock store: copy the saved preferences there so the switch still works. Removed with the mock layer. */
function bridgeToMock(settings: UserSettings) {
  db.settings = structuredClone(settings)
  emitDbChange()
}

export async function getSettings(): Promise<UserSettings> {
  const settings = toSettings(await api.get<ApiSettings>('/users/me/settings'))
  bridgeToMock(settings)
  return settings
}

export async function updateSettings(patch: { notifications?: Partial<UserSettings['notifications']>; ai?: Partial<UserSettings['ai']> }): Promise<UserSettings> {
  const n = patch.notifications
  const a = patch.ai
  const body = {
    ...(n && { notifications: only({ email_reminders: n.emailReminders, remind_days_before: n.remindDaysBefore, weekly_digest: n.weeklyDigest, in_app_alerts: n.inAppAlerts }) }),
    ...(a && { ai: only({ explanation_style: a.explanationStyle, answer_length: a.answerLength, default_scope: a.defaultScope }) }),
  }
  const settings = toSettings(await api.patch<ApiSettings>('/users/me/settings', body))
  bridgeToMock(settings)
  emitChange('settings') // e.g. "In-app alerts" changes the sidebar badge and the bell
  return settings
}

// ---------- signed-in devices ----------

export interface LoginSession {
  id: number
  device: string
  ipAddress: string | null
  signedInAt: string
  lastActive: string | null
  current: boolean
}

interface ApiSession {
  id: number
  device: string
  ip_address: string | null
  signed_in_at: string
  last_active_at: string | null
  expires_at: string
  current: boolean
}

/** The `refresh_tokens` rows that are still valid: one per device you're signed in on. */
export async function listLoginSessions(): Promise<LoginSession[]> {
  const rows = await api.get<ApiSession[]>('/users/me/sessions')
  return rows.map((s) => ({ id: s.id, device: s.device, ipAddress: s.ip_address, signedInAt: s.signed_in_at, lastActive: s.last_active_at, current: s.current }))
}

/** Revoke every refresh token except this device's. → how many were signed out. */
export async function signOutOtherSessions(): Promise<number> {
  return (await api.post<{ revoked: number }>('/users/me/sessions/revoke-others')).revoked
}

export async function signOutSession(id: number): Promise<void> {
  await api.delete(`/users/me/sessions/${id}`)
}

// ---------- your data ----------

/** Everything you own, as the JSON file the API builds (data portability, NFR-12). */
export async function exportMyData(): Promise<string> {
  return (await apiFetch('GET', '/users/me/export')).text()
}

/**
 * Delete the account for good: the API removes the contracts, uploaded files, AI analysis, vectors, reminders, chats
 * and reports, then this device is signed out. Needs the email typed out AND the password (an open laptop alone isn't
 * enough to wipe someone's account).
 */
export async function deleteAccount(confirmEmail: string, password: string): Promise<void> {
  try {
    await api.delete('/users/me', { confirm_email: confirmEmail.trim(), password })
  } catch (e) {
    throw asValidationError(e, { confirmEmail: 'confirm' })
  }
  logout('user')
}
