/** Step 8.2 — reminders: what each action sends, and that every change tells the badge, bell and pages to reload. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

function json(status: number, body?: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const ROW = { id: 3, contract_id: 7, title: 'Give notice', reminder_type: 'renewal', due_date: '2027-01-10', priority: 'high', status: 'pending', source: 'manual', contract_title: 'Lease' }

let reminders: typeof import('./reminders')
let changes: typeof import('./changes')
let calls: { method: string; path: string; body: unknown }[]
beforeEach(async () => {
  vi.resetModules()
  reminders = await import('./reminders')
  changes = await import('./changes')
  calls = []
  vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? 'GET'
    const path = url.replace('/api/v1', '')
    calls.push({ method, path, body: init.body ? JSON.parse(String(init.body)) : undefined })
    if (path === '/reminders' && method === 'GET') return json(200, [ROW, { ...ROW, id: 4, status: 'dismissed' }])
    if (path === '/reminders/badge') return json(200, { count: 2 })
    if (method === 'DELETE') return json(204)
    return json(200, { ...ROW, due_date: '2027-01-17' })
  })
})
afterEach(() => vi.unstubAllGlobals())

describe('reminders', () => {
  it('lists reminders without the deleted ones, with the contract title', async () => {
    const rows = await reminders.listReminders()
    expect(rows.map((r) => [r.id, r.contractTitle, r.dueDate])).toEqual([[3, 'Lease', '2027-01-10']])
  })

  it('sends only the fields that were given, in the API names', async () => {
    await reminders.createReminder({ title: 'Pay rent', dueDate: '2027-02-05', reminderType: 'payment', priority: 'medium', contractId: null })
    await reminders.updateReminder(3, { priority: 'low' })
    expect(calls.map((c) => c.body)).toEqual([
      { title: 'Pay rent', due_date: '2027-02-05', reminder_type: 'payment', priority: 'medium', contract_id: null }, // null = no contract
      { priority: 'low' },
    ])
  })

  it('every change emits "reminders" once; snooze returns the new date', async () => {
    const heard = vi.fn()
    changes.onChange(['reminders'], heard)
    await reminders.completeReminder(3)
    await reminders.reopenReminder(3)
    expect(await reminders.snoozeReminder(3, 7)).toBe('2027-01-17')
    await reminders.deleteReminder(3)
    await reminders.restoreReminder(3)
    expect(calls.map((c) => `${c.method} ${c.path}`)).toEqual([
      'POST /reminders/3/complete', 'POST /reminders/3/reopen', 'POST /reminders/3/snooze', 'DELETE /reminders/3', 'POST /reminders/3/restore',
    ])
    expect(calls[2]!.body).toEqual({ days: 7 })
    expect(heard).toHaveBeenCalledTimes(5)
  })

  it('a failed change does not emit (nothing changed), and the badge number comes from the API', async () => {
    const heard = vi.fn()
    changes.onChange(['reminders'], heard)
    vi.stubGlobal('fetch', async () => json(404, { error: { code: 'REMINDER_NOT_FOUND', message: 'Reminder not found.' } }))
    await expect(reminders.completeReminder(99)).rejects.toMatchObject({ status: 404, code: 'REMINDER_NOT_FOUND' })
    expect(heard).not.toHaveBeenCalled()
    vi.stubGlobal('fetch', async () => json(200, { count: 2 }))
    expect(await reminders.reminderBadgeCount()).toBe(2)
  })
})
