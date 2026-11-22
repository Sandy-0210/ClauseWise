/** Step 7.5 — contract details, clause explanations, risks and compare, against a fake `fetch` that plays the API. */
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

const contract = { id: 7, title: 'Lease', contract_type: 'rental', status: 'active', counterparty: null, effective_date: '2026-02-01', expiry_date: '2027-01-31', auto_renewal: false,
  notice_period_days: 60, contract_value: null, currency: 'INR', risk_score: 62, risk_level: 'high', open_risks: 4, is_favorite: false, created_at: 'x', updated_at: 'x' }
const clause = { id: 3, clause_type: 'payment', title: 'Rent', original_text: 'Rs. 25,000 per month.', plain_english: 'You pay Rs. 25,000 a month.', plain_english_source: 'ai', page_number: 1, importance: 'high', confidence: '0.95' }

let svc: typeof import('./contractDetails')
let changes: typeof import('./changes')
beforeEach(async () => {
  vi.resetModules()
  svc = await import('./contractDetails')
  changes = await import('./changes')
})
afterEach(() => vi.unstubAllGlobals())

describe('contract details', () => {
  it('maps the one response, with page text left to load later', async () => {
    fakeApi(() =>
      json(200, {
        contract, executive_summary: null, detailed_summary: ['Rent is Rs. 25,000.'], governing_law: 'India', entities: [], clauses: [clause], risks: [], payments: [],
        documents: [{ id: 9, original_filename: 'lease.pdf', file_size_bytes: 10, page_count: 2, is_scanned: false, status: 'completed', uploaded_at: '2026-11-15T10:00:00Z' }],
        reminders: [{ id: 1, contract_id: 7, title: 'Pay rent', reminder_type: 'payment', due_date: '2026-12-05', priority: 'medium', status: 'dismissed', source: 'auto' }],
      }),
    )
    const d = await svc.getContractDetails(7)
    expect(d.executiveSummary).toBe('') // no summary yet: empty, not "null"
    expect(d.clauses[0]).toMatchObject({ plainEnglishSource: 'ai', confidence: 0.95 })
    expect(d.documents[0]).toMatchObject({ id: 9, pages: [] })
    expect(d.reminders).toEqual([]) // dismissed ones are hidden
  })

  it('turns a 404 into NotFoundError (someone else\'s contract looks the same as a missing one)', async () => {
    fakeApi(() => json(404, { error: { code: 'CONTRACT_NOT_FOUND', message: 'Contract not found.' } }))
    await expect(svc.getContractDetails(99)).rejects.toBeInstanceOf(svc.NotFoundError)
  })

  it('sends only the changed fields, in API names, money as a decimal string and null to clear', async () => {
    const calls = fakeApi(() => json(200, contract))
    await svc.updateContract(7, { contractValue: 240000, expiryDate: null, counterparty: 'Prestige' })
    expect(calls[0]!.body).toEqual({ contract_value: '240000.00', expiry_date: null, counterparty: 'Prestige' })
  })

  it('picks the newest finished document as the source of the analysis', () => {
    const doc = (id: number, status: string, uploadedAt: string) => ({ id, status, uploadedAt, originalFilename: '', fileSizeBytes: 0, pageCount: 1, isScanned: false, pages: [] })
    const data = { documents: [doc(1, 'completed', '2026-11-01'), doc(2, 'completed', '2026-11-10'), doc(3, 'failed', '2026-11-12')] } as unknown as Parameters<typeof svc.analysedDocument>[0]
    expect(svc.analysedDocument(data)?.id).toBe(2)
  })
})

describe('clauses and risks', () => {
  it('saves your own explanation and asks the AI again', async () => {
    const calls = fakeApi((c) => json(200, c.url.endsWith('/explain') ? clause : { ...clause, plain_english: 'Mine', plain_english_source: 'user' }))
    expect((await svc.saveClauseExplanation(3, '  Mine ')).plainEnglishSource).toBe('user')
    expect(calls[0]).toMatchObject({ method: 'PATCH', url: '/api/v1/clauses/3', body: { plain_english: 'Mine' } })
    expect((await svc.explainClauseAgain(3)).plainEnglishSource).toBe('ai')
  })

  it("passes on the API's refusal when the AI's text has a number that isn't in the clause", async () => {
    fakeApi(() => json(422, { error: { code: 'EXPLANATION_FAILED', message: "The AI couldn't write an explanation that matches the clause's numbers." } }))
    const err = await svc.explainClauseAgain(3).catch((e) => e)
    expect([err.code, err.message]).toEqual(['EXPLANATION_FAILED', "The AI couldn't write an explanation that matches the clause's numbers."])
  })

  it('reviews a risk, returns the new open count and tells the other screens', async () => {
    const calls = fakeApi(() => json(200, { risk: {}, contract_open_risks: 3 }))
    const heard = vi.fn()
    changes.onChange(['risks'], heard)
    expect(await svc.updateRiskStatus(5, 'reviewed')).toBe(3)
    expect(calls[0]).toMatchObject({ method: 'PATCH', url: '/api/v1/risks/5', body: { review_status: 'reviewed' } })
    expect(heard).toHaveBeenCalledOnce()
  })

  it('lists portfolio risks across pages, with the riskiest contracts from the summary', async () => {
    const { listPortfolioRisks } = await import('./risks')
    const risk = (id: number) => ({ id, clause_id: null, title: `Risk ${id}`, category: 'financial', severity: 'high', explanation: '…', recommendation: null, page_number: 1, review_status: 'open',
      contract_id: 7, contract_title: 'Lease', contract_type: 'rental', document_id: 9, clause_title: null })
    fakeApi((c) => {
      if (c.url.includes('/summary')) return json(200, { riskiest_contracts: [{ id: 7, title: 'Lease', contract_type: 'rental', risk_score: 62, risk_level: 'high', open_risks: 2 }] })
      const page = Number(new URL(c.url, 'http://x').searchParams.get('page'))
      return json(200, { items: page === 1 ? [risk(1)] : [risk(2)], total_pages: 2 })
    })
    const r = await listPortfolioRisks()
    expect(r.risks.map((x) => [x.id, x.contractTitle, x.documentId])).toEqual([[1, 'Lease', 9], [2, 'Lease', 9]])
    expect(r.contracts[0]).toEqual({ id: 7, title: 'Lease', contractType: 'rental', riskScore: 62, riskLevel: 'high', openRisks: 2 })
  })
})

describe('compare', () => {
  it('asks for two contracts and keeps the rows as the API made them', async () => {
    const { compareContracts } = await import('./contracts')
    const calls = fakeApi(() => json(200, { contract_a: { id: 1, title: 'A' }, contract_b: { id: 2, title: 'B' }, rows: [{ aspect: 'Type', a: 'Rental / Lease', b: 'Service / Vendor', same: false }], differences: ['Type'] }))
    const r = await compareContracts(1, 2)
    expect(calls[0]!.body).toEqual({ contract_a_id: 1, contract_b_id: 2 })
    expect([r.a.title, r.rows[0]!.same, r.differences]).toEqual(['A', false, ['Type']])
  })
})
