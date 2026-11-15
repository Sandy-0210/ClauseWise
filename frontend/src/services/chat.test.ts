/** Step 7.6 — the assistant: Server-Sent Events, streaming, Stop, errors and search by meaning. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

type Chat = typeof import('./chat')

const msg = (id: number, role: 'user' | 'assistant', content: string, extra: Record<string, unknown> = {}) => ({
  id, role, content, sources: [], grounded: true, stopped: false, feedback: null, latency_ms: null, created_at: '2026-11-15T10:00:00Z', ...extra,
})

function json(status: number, body?: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

/** A streamed response whose body arrives in the given chunks (split anywhere, like the network does). */
function sseResponse(chunks: string[]) {
  const enc = new TextEncoder()
  return new Response(new ReadableStream({ start(c) { chunks.forEach((x) => c.enqueue(enc.encode(x))); c.close() } }), { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
}

const ev = (event: string, data: unknown) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`

let chat: Chat
beforeEach(async () => {
  vi.resetModules()
  chat = await import('./chat')
})
afterEach(() => vi.unstubAllGlobals())

describe('Server-Sent Events', () => {
  it('rebuilds events that arrive cut into pieces', () => {
    const seen: unknown[] = []
    const feed = chat.createSseParser((e) => seen.push(e))
    const all = ev('token', { text: 'Two ' }) + ev('token', { text: 'months [1].' })
    feed(all.slice(0, 7))
    feed(all.slice(7, 31))
    feed(all.slice(31))
    expect(seen).toEqual([{ event: 'token', data: { text: 'Two ' } }, { event: 'token', data: { text: 'months [1].' } }])
  })
})

describe('asking', () => {
  it('streams the answer token by token and returns the saved messages with their citations', async () => {
    const body = ev('retrieved', { source_count: 2, standalone_question: 'What notice must I give?' }) + ev('token', { text: 'Two months' }) + ev('token', { text: ' [1].' }) +
      ev('done', { user_message: msg(1, 'user', 'Notice?'), assistant_message: msg(2, 'assistant', 'Two months [1].', { sources: [{ index: 1, contract_id: 7, contract_title: 'Lease', document_id: 9, file_name: 'lease.pdf', page_number: 2, snippet: 'two (2) months', score: 0.61 }] }) })
    let sent: RequestInit | undefined
    vi.stubGlobal('fetch', async (_url: string, init: RequestInit) => {
      sent = init
      return sseResponse([body.slice(0, 40), body.slice(40, 90), body.slice(90)])
    })
    const partials: string[] = []
    const retrieved = vi.fn()
    const r = await chat.askQuestion(3, 'Notice?', { onToken: (p) => partials.push(p), onRetrieved: retrieved })
    expect(JSON.parse(String(sent!.body))).toEqual({ content: 'Notice?' })
    expect(retrieved).toHaveBeenCalledWith({ sourceCount: 2, standaloneQuestion: 'What notice must I give?' })
    expect(partials).toEqual(['Two months', 'Two months [1].'])
    expect(r.assistant?.sources[0]).toMatchObject({ index: 1, contractId: 7, pageNumber: 2, score: 0.61 })
  })

  it("reports the server's error event (e.g. Ollama not running) instead of an empty answer", async () => {
    vi.stubGlobal('fetch', async () => sseResponse([ev('error', { code: 'LLM_UNAVAILABLE', message: 'The AI model is not running. Start Ollama and try again.' })]))
    const err = await chat.askQuestion(3, 'Notice?', { onToken: () => {} }).catch((e) => e)
    expect([err.code, err.message]).toEqual(['LLM_UNAVAILABLE', 'The AI model is not running. Start Ollama and try again.'])
  })

  it('after Stop, reads back what the server saved (the question and the partial answer, marked stopped)', async () => {
    vi.useFakeTimers()
    const controller = new AbortController()
    vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
      if (url.endsWith('/stream')) {
        return new Promise((_, reject) => init.signal!.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError'))))
      }
      return json(200, { id: 3, title: 't', scope: 'all', contract_ids: [], message_count: 2, created_at: '', updated_at: '', messages: [msg(5, 'user', 'Notice?'), msg(6, 'assistant', 'Two mo', { stopped: true })] })
    })
    const asking = chat.askQuestion(3, 'Notice?', { onToken: () => {} }, controller.signal)
    controller.abort()
    await vi.advanceTimersByTimeAsync(500)
    const r = await asking
    vi.useRealTimers()
    expect([r.user.id, r.assistant?.content, r.assistant?.stopped]).toEqual([5, 'Two mo', true])
  })
})

describe('chats and search', () => {
  it('creates a chat with the API names and an empty list for "all contracts"', async () => {
    let body: unknown
    vi.stubGlobal('fetch', async (_url: string, init: RequestInit) => {
      body = JSON.parse(String(init.body))
      return json(201, { id: 3, title: 'Notice?', scope: 'all', contract_ids: [], message_count: 0, created_at: '', updated_at: '', messages: [] })
    })
    await chat.createSession({ title: 'Notice?', scope: 'all', contractIds: [7] })
    expect(body).toEqual({ title: 'Notice?', scope: 'all', contract_ids: [] })
  })

  it('searches by meaning and maps each contract once', async () => {
    const { searchByMeaning } = await import('./contracts')
    let url = ''
    vi.stubGlobal('fetch', async (u: string) => {
      url = u
      return json(200, { query: 'leave early', results: [{ contract_id: 7, contract_title: 'Lease', contract_type: 'rental', document_id: 9, page_number: 1, snippet: 'lock-in of six (6) months', score: 0.42, matches: 3 }] })
    })
    const hits = await searchByMeaning(' leave early ')
    expect(url).toBe('/api/v1/contracts/search/semantic?q=leave+early&limit=20')
    expect(hits).toEqual([{ contractId: 7, contractTitle: 'Lease', contractType: 'rental', documentId: 9, pageNumber: 1, snippet: 'lock-in of six (6) months', score: 0.42, matches: 3 }])
  })
})

describe('source cards', () => {
  it('start the quoted passage at the sentence the answer used', async () => {
    const { focusSnippet } = await import('@/lib/chat')
    const passage = 'The Tenant shall pay the monthly society maintenance charge of Rs. 3,000. Minor repairs are paid by the Tenant. After the lock-in period, either party may terminate this Agreement by giving two (2) months written notice.'
    expect(focusSnippet(passage, 'Either party may terminate by giving two (2) months written notice [1].')).toBe('… After the lock-in period, either party may terminate this Agreement by giving two (2) months written notice.')
    expect(focusSnippet(passage, 'The maintenance charge is Rs. 3,000 [1].')).toBe(passage) // already starts at the right sentence
  })
})
