/** Step 7.4 — uploads (XMLHttpRequest with progress), processing status, the documents list and page text. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

type Docs = typeof import('./documents')

/** A fake XMLHttpRequest: records what was sent and answers with the next reply in `replies`. */
let replies: { status: number; body: unknown }[] = []
const sent: { headers: Record<string, string>; form: FormData }[] = []

class FakeXhr {
  status = 0
  responseText = ''
  headers: Record<string, string> = {}
  upload: { onprogress: ((e: { lengthComputable: boolean; loaded: number; total: number }) => void) | null } = { onprogress: null }
  onload: (() => void) | null = null
  onerror: (() => void) | null = null
  onabort: (() => void) | null = null
  open() {}
  setRequestHeader(k: string, v: string) {
    this.headers[k] = v
  }
  getResponseHeader() {
    return 'req-1'
  }
  abort() {
    this.onabort?.()
  }
  send(form: FormData) {
    sent.push({ headers: this.headers, form })
    const reply = replies.shift()!
    this.upload.onprogress?.({ lengthComputable: true, loaded: 50, total: 100 })
    this.upload.onprogress?.({ lengthComputable: true, loaded: 100, total: 100 })
    this.status = reply.status
    this.responseText = JSON.stringify(reply.body)
    queueMicrotask(() => this.onload?.())
  }
}

function json(status: number, body?: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

let docs: Docs
beforeEach(async () => {
  vi.resetModules()
  replies = []
  sent.length = 0
  vi.stubGlobal('XMLHttpRequest', FakeXhr)
  docs = await import('./documents')
  ;(await import('./api')).setAccessToken('acc-1')
})
afterEach(() => vi.unstubAllGlobals())

const file = () => new File(['%PDF-1.7 test'], 'lease.pdf', { type: 'application/pdf' })
const meta = { title: 'Flat lease', contractType: 'rental' as const, counterparty: ' Prestige ', existingContractId: null }

describe('upload', () => {
  it('sends the file and the new contract details with the token, reporting progress', async () => {
    replies.push({ status: 202, body: { document_id: 7, contract_id: 3, job_id: 1, status: 'uploaded', new_contract: true } })
    const progress: number[] = []
    const r = await docs.uploadDocument(file(), meta, (p) => progress.push(p))
    expect(r).toEqual({ documentId: 7, contractId: 3 })
    expect(progress).toEqual([50, 100])
    expect(sent[0]!.headers.Authorization).toBe('Bearer acc-1')
    const f = sent[0]!.form
    expect([f.get('title'), f.get('contract_type'), f.get('counterparty'), f.get('contract_id')]).toEqual(['Flat lease', 'rental', 'Prestige', null])
    expect((f.get('file') as File).name).toBe('lease.pdf')
  })

  it('a new version sends only the contract it belongs to', async () => {
    replies.push({ status: 202, body: { document_id: 8, contract_id: 3 } })
    await docs.uploadDocument(file(), { ...meta, existingContractId: 3 }, () => {})
    expect([sent[0]!.form.get('contract_id'), sent[0]!.form.get('title')]).toEqual(['3', null])
  })

  it('reports an exact duplicate with the contract it is already in', async () => {
    replies.push({ status: 409, body: { error: { code: 'DUPLICATE_FILE', message: 'You already uploaded this exact file (in “Lease”).', details: { document_id: 1, contract_id: 9, contract_title: 'Lease' } } } })
    const err = await docs.uploadDocument(file(), meta, () => {}).catch((e) => e)
    expect(err).toBeInstanceOf(docs.DuplicateFileError)
    expect([err.contractId, err.message]).toEqual([9, 'You already uploaded this exact file (in “Lease”).'])
  })

  it("passes the API's own message for other refusals (e.g. not a PDF)", async () => {
    replies.push({ status: 400, body: { error: { code: 'NOT_A_PDF', message: "This file isn't a PDF." } } })
    const err = await docs.uploadDocument(file(), meta, () => {}).catch((e) => e)
    expect([err.code, err.message]).toEqual(['NOT_A_PDF', "This file isn't a PDF."])
  })

  it('renews an expired token once and sends again', async () => {
    replies.push({ status: 401, body: { error: { code: 'TOKEN_EXPIRED', message: 'expired' } } }, { status: 202, body: { document_id: 7, contract_id: 3 } })
    vi.stubGlobal('fetch', async () => json(200, { access_token: 'acc-2', user: null }))
    await docs.uploadDocument(file(), meta, () => {})
    expect(sent.map((s) => s.headers.Authorization)).toEqual(['Bearer acc-1', 'Bearer acc-2'])
  })
})

describe('processing status and documents', () => {
  it('shows a queued upload as the first step, a failure with the step it stopped at, and a completion note', async () => {
    const answers = [
      { document_id: 7, contract_id: 3, status: 'uploaded', stage: null, progress: 0, error_message: null },
      { document_id: 7, contract_id: 3, status: 'failed', stage: 'embedding', progress: 85, error_message: 'The search index is not running.' },
      { document_id: 7, contract_id: 3, status: 'completed', stage: 'analyzing', progress: 100, error_message: 'The text is ready, but the contract analysis could not be completed.' },
    ]
    vi.stubGlobal('fetch', async () => json(200, answers.shift()))
    expect(await docs.getProcessingStatus(7)).toMatchObject({ stage: 'extracting', progress: 0, errorMessage: null })
    expect(await docs.getProcessingStatus(7)).toMatchObject({ stage: 'failed', failedAt: 'embedding', errorMessage: 'The search index is not running.' })
    expect(await docs.getProcessingStatus(7)).toMatchObject({ stage: 'completed', errorMessage: null, note: 'The text is ready, but the contract analysis could not be completed.' })
  })

  it('lists every document across pages and knows which may be deleted', async () => {
    const row = (id: number, status: string, only: boolean) => ({ id, contract_id: 1, contract_title: 'Lease', original_filename: `f${id}.pdf`, file_size_bytes: 10, page_count: 2, is_scanned: false, status, error_message: status === 'failed' ? 'No text' : null, uploaded_at: '2026-11-15T10:00:00Z', is_only_document: only })
    const pages = [
      { items: [row(1, 'completed', true), row(2, 'analyzing', false)], total_pages: 2 },
      { items: [row(3, 'failed', true)], total_pages: 2 },
    ]
    vi.stubGlobal('fetch', async (url: string) => json(200, pages[Number(new URL(url, 'http://x').searchParams.get('page')) - 1]))
    const rows = await docs.listDocuments()
    expect(rows.map((r) => [r.id, r.status, r.stage, r.progress, r.ownsDraftContract])).toEqual([
      [1, 'completed', null, 100, false],
      [2, 'processing', 'analyzing', 92, false],
      [3, 'failed', 'failed', 0, true], // a failed first upload: deleting it removes its empty draft contract too
    ])
  })

  it("refuses to delete a contract's only file with a clear error", async () => {
    vi.stubGlobal('fetch', async () => json(409, { error: { code: 'ONLY_DOCUMENT', message: "This is the contract's only document. Delete the contract instead." } }))
    const err = await docs.deleteDocument(1).catch((e) => e)
    expect(err).toBeInstanceOf(docs.LastDocumentError)
  })

  it('reads page text with the OCR confidence', async () => {
    vi.stubGlobal('fetch', async () => json(200, { document_id: 1, page_number: 2, page_count: 3, text: 'Rent: Rs. 25,000', ocr_used: true, ocr_confidence: 66.5 }))
    const p = await docs.getPageText(1, 2)
    expect(p).toEqual({ pageNumber: 2, pageCount: 3, text: 'Rent: Rs. 25,000', ocrUsed: true, ocrConfidence: 66.5 })
    expect(p.ocrConfidence! < docs.OCR_WARNING_BELOW).toBe(true)
  })
})
