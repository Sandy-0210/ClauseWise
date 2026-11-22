/** Step 7.3 — contracts, dashboard, reminders and the bell, against a fake `fetch` that plays the API. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

interface Call {
  url: string
  method: string
  body: unknown
}

function json(status: number, body?: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function fakeApi(handler: (call: Call) => Response) {
  const calls: Call[] = []
  vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
    const call = { url, method: init.method ?? 'GET', body: init.body ? JSON.parse(String(init.body)) : undefined }
    calls.push(call)
    return handler(call)
  })
  return calls
}

const contract = (id: number) => ({
  id, title: `Contract ${id}`, contract_type: 'rental', status: 'active', counterparty: null, effective_date: null, expiry_date: '2027-01-31',
  auto_renewal: false, notice_period_days: 60, contract_value: '1000.00', currency: 'INR', risk_score: 62, risk_level: 'medium',
  open_risks: 4, is_favorite: false, created_at: '2026-11-15T10:00:00Z', updated_at: '2026-11-15T10:00:00Z',
})
const page = (ids: number[], p: number, totalPages: number) => ({
  items: ids.map(contract), total: 250, page: p, page_size: 100, total_pages: totalPages,
  status_counts: { all: 250, active: 200, expiring_soon: 10, expired: 40, archived: 3 },
})

let changes: typeof import('./changes')
beforeEach(async () => {
  vi.resetModules()
  changes = await import('./changes')
})
afterEach(() => vi.unstubAllGlobals())

describe('contracts', () => {
  it("sends the page's filters in the API's names and leaves out the defaults", async () => {
    const { listContracts } = await import('./contracts')
    const calls = fakeApi(() => json(200, page([1], 1, 1)))
    const r = await listContracts({ search: ' lease ', status: 'active', contractType: 'rental', riskLevel: 'all', favoritesOnly: false, sortBy: 'expiryDate', order: 'asc', page: 2, pageSize: 10 })
    expect(calls[0]!.url).toBe('/api/v1/contracts?search=lease&status=active&contract_type=rental&sort_by=expiry_date&order=asc&page=2&page_size=10')
    expect([r.pageSize, r.totalPages, r.statusCounts.expiring_soon, r.items[0]!.contractValue]).toEqual([100, 1, 10, 1000])
  })

  it('exports every match page by page, because the API sends at most 100 at a time', async () => {
    const { listAllContracts } = await import('./contracts')
    const calls = fakeApi((c) => {
      const p = Number(new URL(c.url, 'http://x').searchParams.get('page'))
      return json(200, page(p < 3 ? Array.from({ length: 100 }, (_, i) => (p - 1) * 100 + i + 1) : Array.from({ length: 50 }, (_, i) => 201 + i), p, 3))
    })
    const all = await listAllContracts({ status: 'all' })
    expect(all).toHaveLength(250)
    expect(new Set(all.map((c) => c.id)).size).toBe(250)
    expect(calls.every((c) => c.url.includes('page_size=100'))).toBe(true)
  })

  it('archives, restores and deletes through the bulk endpoint, and tells the other screens', async () => {
    const { archiveContracts, deleteContracts, restoreContracts } = await import('./contracts')
    const calls = fakeApi(() => json(200, { action: 'x', affected: 2 }))
    const heard = vi.fn()
    changes.onChange(['reminders'], heard) // archiving a contract changes its reminders too
    await archiveContracts([4, 5])
    await restoreContracts([4, 5])
    await deleteContracts([4])
    expect(calls.map((c) => c.body)).toEqual([{ ids: [4, 5], action: 'archive' }, { ids: [4, 5], action: 'restore' }, { ids: [4], action: 'delete' }])
    expect(heard).toHaveBeenCalledTimes(3)
  })
})

describe('dashboard', () => {
  it('maps the one response and shares it between the page and the bell', async () => {
    const { getDashboard } = await import('./dashboard')
    const calls = fakeApi(() =>
      json(200, {
        stats: { total_contracts: 2, active_contracts: 2, expiring_in_30_days: 1, high_risk_contracts: 0, open_risks: 4, portfolio_value: '1500000.00' },
        risk_distribution: [{ level: 'medium', count: 1 }],
        contracts_by_type: [{ type: 'rental', count: 2 }],
        expiry_timeline: [{ month: '2027-01', count: 1, titles: ['Contract 1'] }],
        upcoming_deadlines: [{ id: 9, contract_id: 1, contract_title: 'Contract 1', title: 'Pay rent', reminder_type: 'payment', due_date: '2026-12-05', priority: 'medium', status: 'pending', source: 'auto' }],
        needs_attention: [contract(1)],
        recent_activity: [{ id: 3, action: 'analyzed', message: 'Analysed Contract 1', contract_id: 1, created_at: '2026-11-15T10:00:00Z' }, { id: 4, action: 'brand_new', message: '?', contract_id: null, created_at: 'x' }],
      }),
    )
    const [a, b] = await Promise.all([getDashboard(), getDashboard()])
    expect(calls).toHaveLength(1) // two callers, one request
    expect(a).toBe(b)
    expect(a.stats.portfolioValue).toBe(1500000)
    expect(a.expiryTimeline[0]!.label).toBe('Jan')
    expect(a.upcomingDeadlines[0]).toMatchObject({ id: 9, contractTitle: 'Contract 1', dueDate: '2026-12-05' })
    expect(a.recentActivity.map((x) => x.id)).toEqual([3]) // an action the frontend doesn't know is left out
  })
})

describe('reminders', () => {
  it("creates with the API's names and refreshes the badge and bell", async () => {
    const { createReminder, reminderBadgeCount } = await import('./reminders')
    const calls = fakeApi((c) =>
      c.url.endsWith('/badge') ? json(200, { count: 3 }) : json(201, { id: 1, contract_id: 7, contract_title: 'Lease', title: 'Renew', reminder_type: 'renewal_notice', due_date: '2026-12-01', priority: 'high', status: 'pending', source: 'manual' }),
    )
    const bell = vi.fn()
    changes.onChange(['notifications'], bell)
    await createReminder({ title: 'Renew', dueDate: '2026-12-01', reminderType: 'renewal_notice', priority: 'high', contractId: 7 })
    expect(calls[0]!.body).toEqual({ title: 'Renew', due_date: '2026-12-01', reminder_type: 'renewal_notice', priority: 'high', contract_id: 7 })
    expect(bell).toHaveBeenCalledOnce()
    expect(await reminderBadgeCount()).toBe(3)
  })
})

describe('notifications bell', () => {
  it('remembers what was read, per user, in this browser', async () => {
    const store = new Map<string, string>()
    vi.stubGlobal('localStorage', { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => store.set(k, v) })
    const auth = await import('./auth')
    fakeApi(() => json(200, { access_token: 'a', user: { id: 42, email: 'a@b.in', full_name: 'A B', organization: null, theme_preference: 'system', created_at: '' } }))
    await auth.login('a@b.in', 'Secret123', false)

    const { markNotificationsRead } = await import('./notifications')
    const heard = vi.fn()
    changes.onChange(['notifications'], heard)
    markNotificationsRead(['rem-9-2026-12-05'])
    expect(JSON.parse(store.get('clausewise-read-notifications-42')!)).toEqual(['rem-9-2026-12-05'])
    expect(heard).toHaveBeenCalledOnce()
  })
})
