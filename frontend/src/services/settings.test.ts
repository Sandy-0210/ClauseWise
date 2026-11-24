/** Step 8.2 — the parts of Settings not covered in auth.test.ts: email taken, password rules, devices, export. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

function json(status: number, body?: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

let settings: typeof import('./settings')
let calls: string[]
function fakeApi(handler: (method: string, path: string) => Response) {
  calls = []
  vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? 'GET'
    const path = url.replace('/api/v1', '')
    calls.push(`${method} ${path}`)
    return handler(method, path)
  })
}
beforeEach(async () => {
  vi.resetModules()
  settings = await import('./settings')
})
afterEach(() => vi.unstubAllGlobals())

describe('settings', () => {
  it('an email used by another account is shown on the email field', async () => {
    fakeApi(() => json(409, { error: { code: 'EMAIL_TAKEN', message: 'Email already registered.' } }))
    const e = await settings.updateProfile({ fullName: 'A', email: 'b@c.in', organization: '' }).catch((x) => x)
    expect([e.name, e.field, e.message]).toEqual(['ValidationError', 'email', 'This email is already used by another account.'])
  })

  it('password rules match the API (8+ characters, a letter, a number)', () => {
    expect(settings.passwordProblems('Contract2026')).toEqual([])
    expect(settings.passwordProblems('short1')).toEqual(['at least 8 characters'])
    expect(settings.passwordProblems('12345678')).toEqual(['a letter'])
    expect(settings.passwordProblems('')).toEqual(['at least 8 characters', 'a letter', 'a number'])
  })

  it('reads the preferences in the frontend names', async () => {
    fakeApi(() => json(200, {
      notifications: { email_reminders: true, remind_days_before: 7, weekly_digest: false, in_app_alerts: true },
      ai: { explanation_style: 'simple', answer_length: 'short', default_scope: 'all' },
    }))
    expect(await settings.getSettings()).toEqual({
      notifications: { emailReminders: true, remindDaysBefore: 7, weeklyDigest: false, inAppAlerts: true },
      ai: { explanationStyle: 'simple', answerLength: 'short', defaultScope: 'all' },
    })
  })

  it('lists signed-in devices and signs them out', async () => {
    fakeApi((_method, path) => {
      if (path === '/users/me/sessions') return json(200, [
        { id: 1, device: 'Chrome on macOS', ip_address: '127.0.0.1', signed_in_at: 'a', last_active_at: null, expires_at: 'z', current: true },
      ])
      if (path === '/users/me/sessions/revoke-others') return json(200, { revoked: 2 })
      return json(204)
    })
    expect(await settings.listLoginSessions()).toEqual([
      { id: 1, device: 'Chrome on macOS', ipAddress: '127.0.0.1', signedInAt: 'a', lastActive: null, current: true },
    ])
    expect(await settings.signOutOtherSessions()).toBe(2)
    await settings.signOutSession(9)
    expect(calls).toEqual(['GET /users/me/sessions', 'POST /users/me/sessions/revoke-others', 'DELETE /users/me/sessions/9'])
  })

  it('exports the data as the text the API sends (a JSON file)', async () => {
    fakeApi(() => new Response('{"user": {}}', { status: 200, headers: { 'Content-Type': 'application/json' } }))
    expect(await settings.exportMyData()).toBe('{"user": {}}')
  })
})
