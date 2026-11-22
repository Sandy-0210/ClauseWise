/** Step 7.2 — signing in / up / out and Settings, against a fake `fetch` that plays the API. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

type Auth = typeof import('./auth')
type Settings = typeof import('./settings')
type Api = typeof import('./api')

interface Call {
  url: string
  method: string
  body: Record<string, unknown> | undefined
}

const USER = { id: 5, email: 'asha@example.com', full_name: 'Asha Rao', organization: null, theme_preference: 'system', created_at: '2026-11-15T10:00:00Z' }

function json(status: number, body?: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}
const apiError = (status: number, code: string, message: string, details: unknown = null) => json(status, { error: { code, message, details } })

function fakeApi(handler: (call: Call) => Response) {
  const calls: Call[] = []
  vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
    const call = { url, method: init.method ?? 'GET', body: init.body ? JSON.parse(String(init.body)) : undefined }
    calls.push(call)
    return handler(call)
  })
  return calls
}

let auth: Auth
let settings: Settings
let api: Api
beforeEach(async () => {
  vi.resetModules()
  api = await import('./api')
  auth = await import('./auth')
  settings = await import('./settings')
})
afterEach(() => vi.unstubAllGlobals())

describe('sign in', () => {
  it('asks for the refresh token as a cookie and keeps the user, not the token, in the session', async () => {
    const calls = fakeApi(() => json(200, { access_token: 'acc', refresh_token: null, user: USER }))
    const session = await auth.login(' Asha@Example.com ', 'Secret123', true)
    expect(calls[0]!.body).toEqual({ email: 'Asha@Example.com', password: 'Secret123', remember_me: true, refresh_in_cookie: true })
    expect(session).toEqual({ user: { id: 5, fullName: 'Asha Rao', email: 'asha@example.com', organization: undefined } })
    expect(auth.getSession()).toBe(session)
    expect(api.hasAccessToken()).toBe(true)
  })

  it('shows one message for a wrong password or unknown email, and the lockout with its seconds', async () => {
    fakeApi(() => apiError(401, 'INVALID_CREDENTIALS', 'Email or password is incorrect.'))
    const wrong = await auth.login('a@b.in', 'x', false).catch((e) => e)
    expect([wrong.name, wrong.field, wrong.message]).toEqual(['ValidationError', 'form', 'Email or password is incorrect.'])

    fakeApi(() => apiError(429, 'TOO_MANY_ATTEMPTS', 'Too many attempts. Try again in 27 seconds.', { retry_after_seconds: 27 }))
    const locked = await auth.login('a@b.in', 'x', false).catch((e) => e)
    expect(locked).toBeInstanceOf(auth.LockedError)
    expect(locked.secondsLeft).toBe(27)
    expect(auth.getSession()).toBeNull()
  })
})

describe('sign up', () => {
  it('registers, then signs in', async () => {
    const calls = fakeApi((c) => (c.url.endsWith('/register') ? json(201, USER) : json(200, { access_token: 'acc', user: USER })))
    await auth.register({ fullName: ' Asha Rao ', email: 'asha@example.com', password: 'Secret123' })
    expect(calls.map((c) => c.url)).toEqual(['/api/v1/auth/register', '/api/v1/auth/login'])
    expect(calls[0]!.body).toEqual({ full_name: 'Asha Rao', email: 'asha@example.com', password: 'Secret123' })
    expect(auth.getSession()?.user.fullName).toBe('Asha Rao')
  })

  it('puts the error on the right field', async () => {
    fakeApi(() => apiError(409, 'EMAIL_TAKEN', 'An account with this email already exists.'))
    expect((await auth.register({ fullName: 'A B', email: 'a@b.in', password: 'Secret123' }).catch((e) => e)).field).toBe('email')

    fakeApi(() => apiError(422, 'VALIDATION_ERROR', 'Some fields are invalid.', [{ field: 'full_name', message: 'Too short' }]))
    const invalid = await auth.register({ fullName: 'A', email: 'a@b.in', password: 'Secret123' }).catch((e) => e)
    expect([invalid.field, invalid.message]).toEqual(['fullName', 'Too short'])
  })
})

describe('staying signed in', () => {
  it('restores the session from the refresh cookie at start-up', async () => {
    fakeApi(() => json(200, { access_token: 'acc', user: USER }))
    await auth.restoreSession()
    expect(auth.getSession()?.user.email).toBe('asha@example.com')
  })

  it('stays signed out when the cookie is missing or dead', async () => {
    fakeApi(() => apiError(401, 'INVALID_REFRESH_TOKEN', 'Your session has ended.'))
    await auth.restoreSession()
    expect(auth.getSession()).toBeNull()
  })

  it('ends the session (reason: expired) when the API refuses to renew it mid-use', async () => {
    fakeApi(() => json(200, { access_token: 'acc', user: USER }))
    await auth.login('asha@example.com', 'Secret123', false)
    fakeApi((c) => (c.url.endsWith('/auth/refresh') ? apiError(401, 'INVALID_REFRESH_TOKEN', 'ended') : apiError(401, 'TOKEN_EXPIRED', 'expired')))
    await api.api.get('/dashboard').catch(() => null)
    expect(auth.getSession()).toBeNull()
    expect(auth.lastSignOutReason).toBe('expired')
  })

  it('signs out: tells the API (cookie) and forgets the user at once', async () => {
    fakeApi(() => json(200, { access_token: 'acc', user: USER }))
    await auth.login('asha@example.com', 'Secret123', false)
    const calls = fakeApi(() => new Response(null, { status: 204 }))
    auth.logout()
    expect(auth.getSession()).toBeNull()
    expect([auth.lastSignOutReason, api.hasAccessToken()]).toEqual(['user', false])
    await vi.waitFor(() => expect(calls.map((c) => c.url)).toEqual(['/api/v1/auth/logout']))
  })
})

describe('settings', () => {
  beforeEach(async () => {
    fakeApi(() => json(200, { access_token: 'acc', user: USER }))
    await auth.login('asha@example.com', 'Secret123', false)
  })

  it('saves the profile and updates the signed-in user everywhere', async () => {
    const calls = fakeApi(() => json(200, { ...USER, full_name: 'Asha R. Rao', organization: 'Rao Design' }))
    await settings.updateProfile({ fullName: 'Asha R. Rao ', email: 'asha@example.com', organization: ' ' })
    expect(calls[0]!.body).toEqual({ full_name: 'Asha R. Rao', email: 'asha@example.com', organization: null })
    expect(auth.getSession()?.user).toMatchObject({ fullName: 'Asha R. Rao', organization: 'Rao Design' })
  })

  it("maps the API's password errors onto the form's fields", async () => {
    fakeApi(() => apiError(400, 'WRONG_PASSWORD', 'Your current password is incorrect.', [{ field: 'current_password', message: 'Your current password is incorrect.' }]))
    expect((await settings.changePassword('bad', 'Newpass123').catch((e) => e)).field).toBe('current')
    fakeApi(() => json(200, { revoked: 2 }))
    expect(await settings.changePassword('Secret123', 'Newpass123')).toBe(2)
  })

  it('sends only the preferences that changed, in the API names', async () => {
    const saved = { notifications: { email_reminders: true, remind_days_before: 7, weekly_digest: false, in_app_alerts: false }, ai: { explanation_style: 'simple', answer_length: 'concise', default_scope: 'all' } }
    const calls = fakeApi(() => json(200, saved))
    const result = await settings.updateSettings({ notifications: { inAppAlerts: false } })
    expect(calls[0]!.body).toEqual({ notifications: { in_app_alerts: false } })
    expect(result.notifications).toEqual({ emailReminders: true, remindDaysBefore: 7, weeklyDigest: false, inAppAlerts: false })
  })

  it('deletes the account only with the password, then signs out', async () => {
    fakeApi(() => apiError(400, 'WRONG_PASSWORD', 'Your password is incorrect.', [{ field: 'password', message: 'Your password is incorrect.' }]))
    expect((await settings.deleteAccount('asha@example.com', 'bad').catch((e) => e)).field).toBe('password')
    expect(auth.getSession()).not.toBeNull()

    const calls = fakeApi(() => new Response(null, { status: 204 }))
    await settings.deleteAccount('asha@example.com', 'Secret123')
    expect(calls[0]).toMatchObject({ method: 'DELETE', url: '/api/v1/users/me', body: { confirm_email: 'asha@example.com', password: 'Secret123' } })
    expect(auth.getSession()).toBeNull()
  })
})
