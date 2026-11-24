/** Step 8.2 — the notifications bell: built from the dashboard, read state kept per user in this browser. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

function json(status: number, body?: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

/** YYYY-MM-DD, `days` from today (local time, like the app). */
function inDays(days: number): string {
  const d = new Date()
  d.setDate(d.getDate() + days)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

const reminder = (id: number, due: string, status = 'pending', contract: number | null = 7) => ({
  id, contract_id: contract, title: `Reminder ${id}`, reminder_type: 'renewal', due_date: due, priority: 'high', status, source: 'auto', contract_title: contract ? 'Lease' : null,
})
const activity = (id: number, action: string) => ({ id, action, message: `${action} ${id}`, contract_id: 7, created_at: '2026-11-20T10:00:00Z' })

const DASHBOARD = {
  stats: { total_contracts: 1, active_contracts: 1, expiring_in_30_days: 0, high_risk_contracts: 0, open_risks: 0, portfolio_value: '0' },
  risk_distribution: [], contracts_by_type: [], expiry_timeline: [], needs_attention: [],
  upcoming_deadlines: [reminder(1, inDays(-2)), reminder(2, inDays(3), 'pending', null), reminder(3, inDays(20)), reminder(4, inDays(1), 'completed')],
  recent_activity: [activity(10, 'uploaded'), activity(11, 'risk_found'), activity(12, 'analyzed'), activity(13, 'analyzed'), activity(14, 'analyzed')],
}

class MemoryStorage {
  data = new Map<string, string>()
  getItem = (k: string) => this.data.get(k) ?? null
  setItem = (k: string, v: string) => void this.data.set(k, v)
}

let n: typeof import('./notifications')
let auth: typeof import('./auth')
let storage: MemoryStorage
async function signIn(id: number) {
  vi.stubGlobal('fetch', async () => json(200, { access_token: 'acc', refresh_token: null, user: { id, email: `u${id}@example.com`, full_name: 'U', organization: null, theme_preference: 'system', created_at: 'x' } }))
  await auth.login(`u${id}@example.com`, 'pw', false)
  vi.stubGlobal('fetch', async (url: string) => json(200, url.endsWith('/settings') ? { notifications: { in_app_alerts: false } } : DASHBOARD))
}
beforeEach(async () => {
  vi.resetModules()
  storage = new MemoryStorage()
  vi.stubGlobal('localStorage', storage)
  auth = await import('./auth')
  n = await import('./notifications')
  await signIn(5)
})
afterEach(() => vi.unstubAllGlobals())

describe('notifications', () => {
  it('shows pending reminders due within 7 days (overdue in red) and the latest 3 analysis results', async () => {
    const list = await n.loadNotifications()
    expect(list.map((x) => [x.id, x.tone, x.href])).toEqual([
      [`rem-1-${inDays(-2)}`, 'danger', '/contracts/7?tab=timeline'],
      [`rem-2-${inDays(3)}`, 'warning', '/reminders'], // not linked to a contract
      ['act-11', 'danger', '/contracts/7?tab=risks'],
      ['act-12', 'info', '/contracts/7'],
      ['act-13', 'info', '/contracts/7'],
    ])
    expect(list[0]!.detail).toBe('2 days overdue · Lease')
    expect(list.every((x) => x.unread)).toBe(true)
  })

  it('remembers what was read, per user, and tells the bell', async () => {
    const changes = await import('./changes')
    const heard = vi.fn()
    changes.onChange(['notifications'], heard)
    n.markNotificationsRead(['act-11'])
    expect((await n.loadNotifications()).filter((x) => !x.unread).map((x) => x.id)).toEqual(['act-11'])
    expect(heard).toHaveBeenCalledOnce()
    await signIn(6) // someone else on the same browser
    expect((await n.loadNotifications()).every((x) => x.unread)).toBe(true)
  })

  it('a corrupt or blocked storage shows everything as unread instead of failing', async () => {
    storage.data.set('clausewise-read-notifications-5', '{not json')
    expect((await n.loadNotifications()).every((x) => x.unread)).toBe(true)
    storage.setItem = () => { throw new Error('QuotaExceededError') }
    expect(() => n.markNotificationsRead(['act-12'])).not.toThrow()
  })

  it('reads the "In-app alerts" switch from the settings', async () => {
    expect(await n.loadInAppAlerts()).toBe(false)
  })
})
