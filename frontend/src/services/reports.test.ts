/** Step 7.7 — reports: what is sent when one is made, and how the list and a report are read. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

function json(status: number, body?: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

let reports: typeof import('./reports')
let changes: typeof import('./changes')
beforeEach(async () => {
  vi.resetModules()
  reports = await import('./reports')
  changes = await import('./changes')
})
afterEach(() => vi.unstubAllGlobals())

describe('reports', () => {
  it('sends the chosen sections for a contract report, and nothing extra for a portfolio report', async () => {
    const bodies: unknown[] = []
    vi.stubGlobal('fetch', async (_url: string, init: RequestInit) => {
      bodies.push(JSON.parse(String(init.body)))
      return json(201, { id: 1, kind: 'contract', title: 'Lease — Contract report', contract_id: 7, generated_at: '2026-11-19T10:00:00Z', risk_level: 'high', content: { kind: 'contract' } })
    })
    const heard = vi.fn()
    changes.onChange(['reports'], heard)
    const steps: string[] = []
    const r = await reports.generateReport({ kind: 'contract', contractId: 7, sections: ['summary', 'risks'] }, (s) => steps.push(s))
    await reports.generateReport({ kind: 'portfolio', contractId: null, sections: [] })
    expect(bodies).toEqual([{ kind: 'contract', contract_id: 7, sections: ['summary', 'risks'] }, { kind: 'portfolio' }])
    expect([r.contractId, r.generatedAt, steps.at(-1)]).toEqual([7, '2026-11-19T10:00:00Z', 'Done'])
    expect(heard).toHaveBeenCalledTimes(2)
  })

  it('lists reports with the risk level they had when made, and returns null for a missing one', async () => {
    vi.stubGlobal('fetch', async (url: string) =>
      url.endsWith('/reports')
        ? json(200, [{ id: 2, kind: 'portfolio', title: 'Portfolio report', contract_id: null, generated_at: 'x', risk_level: null }, { id: 1, kind: 'contract', title: 'Lease', contract_id: 7, generated_at: 'y', risk_level: 'high' }])
        : json(404, { error: { code: 'REPORT_NOT_FOUND', message: 'Report not found.' } }),
    )
    expect((await reports.listReports()).map((r) => [r.id, r.riskLevel])).toEqual([[2, null], [1, 'high']])
    expect(await reports.getReport(99)).toBeNull()
  })

  it('a server error while opening a report is shown, not treated as "missing"; deleting tells the list', async () => {
    vi.stubGlobal('fetch', async () => json(500, { error: { code: 'INTERNAL_ERROR', message: 'Something went wrong.' } }))
    await expect(reports.getReport(1)).rejects.toMatchObject({ status: 500 })
    vi.stubGlobal('fetch', async () => json(204))
    const heard = vi.fn()
    changes.onChange(['reports'], heard)
    await reports.deleteReport(1)
    expect(heard).toHaveBeenCalledOnce()
  })
})
