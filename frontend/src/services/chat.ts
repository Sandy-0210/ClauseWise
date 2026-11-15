import type { ChatMessage, ChatSession, ChatSource, ContractType } from '@/types'
import { api, apiFetch, ApiError } from './api'
import { emitChange } from './changes'
import { listAllContracts } from './contracts'

/**
 * Step 7.6 — the AI assistant on the real API (Phase 5: retrieval from your contracts + a local llama3):
 *   GET/POST          /chat/sessions                       listSessions / createSession
 *   GET/PATCH/DELETE  /chat/sessions/{id}                  getSession / renameSession, updateScope / deleteSession
 *   POST              /chat/sessions/{id}/messages/stream  askQuestion — the answer arrives as Server-Sent Events
 *   POST              /chat/sessions/{id}/messages/{m}/feedback
 */

// ---------- shapes ----------

interface ApiSource {
  index: number
  contract_id: number | null
  contract_title: string
  document_id: number | null
  file_name: string
  page_number: number
  snippet: string
  score: number | null
}

interface ApiMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  sources: ApiSource[]
  grounded: boolean
  stopped: boolean
  feedback: 'up' | 'down' | null
  created_at: string
}

interface ApiSessionRow {
  id: number
  title: string
  scope: ChatSession['scope']
  contract_ids: number[]
  message_count: number
  created_at: string
  updated_at: string
}

type ApiSession = ApiSessionRow & { messages: ApiMessage[] }

const toSource = (s: ApiSource): ChatSource => ({
  index: s.index,
  contractId: s.contract_id,
  contractTitle: s.contract_title,
  documentId: s.document_id,
  fileName: s.file_name,
  pageNumber: s.page_number,
  snippet: s.snippet,
  score: s.score ?? 0,
})

export const toMessage = (m: ApiMessage): ChatMessage => ({
  id: m.id,
  role: m.role,
  content: m.content,
  sources: m.sources.map(toSource),
  grounded: m.grounded,
  stopped: m.stopped,
  feedback: m.feedback,
  createdAt: m.created_at,
})

const toRow = (s: ApiSessionRow): Omit<ChatSession, 'messages'> => ({
  id: s.id,
  title: s.title,
  scope: s.scope,
  contractIds: s.contract_ids,
  createdAt: s.created_at,
  updatedAt: s.updated_at,
})

// ---------- sessions ----------

/** Chats, newest activity first (without their messages: the list only needs titles). */
export async function listSessions(): Promise<Omit<ChatSession, 'messages'>[]> {
  return (await api.get<ApiSessionRow[]>('/chat/sessions')).map(toRow)
}

/** → null if it doesn't exist or isn't yours. */
export async function getSession(id: number): Promise<ChatSession | null> {
  try {
    const s = await api.get<ApiSession>(`/chat/sessions/${id}`)
    return { ...toRow(s), messages: s.messages.map(toMessage) }
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null
    throw e
  }
}

export async function createSession(input: { title: string; scope: ChatSession['scope']; contractIds: number[] }): Promise<ChatSession> {
  const s = await api.post<ApiSession>('/chat/sessions', { title: input.title, scope: input.scope, contract_ids: input.scope === 'all' ? [] : input.contractIds })
  emitChange('chats')
  return { ...toRow(s), messages: [] }
}

export async function renameSession(id: number, title: string): Promise<void> {
  await api.patch(`/chat/sessions/${id}`, { title: title.trim().slice(0, 120) })
  emitChange('chats')
}

export async function updateScope(id: number, scope: ChatSession['scope'], contractIds: number[]): Promise<void> {
  await api.patch(`/chat/sessions/${id}`, { scope, contract_ids: scope === 'all' ? [] : contractIds })
  emitChange('chats')
}

export async function deleteSession(id: number): Promise<void> {
  await api.delete(`/chat/sessions/${id}`)
  emitChange('chats')
}

export async function setFeedback(sessionId: number, messageId: number, feedback: 'up' | 'down' | null): Promise<void> {
  await api.post(`/chat/sessions/${sessionId}/messages/${messageId}/feedback`, { feedback })
}

// ---------- asking (Server-Sent Events) ----------

export interface AskCallbacks {
  /** Retrieval is done (the UI swaps "Searching…" for the answer). `standaloneQuestion` = a follow-up written out in full. */
  onRetrieved?: (info: { sourceCount: number; standaloneQuestion: string }) => void
  /** The answer so far, growing as tokens arrive. */
  onToken: (partial: string) => void
}

export interface SseEvent {
  event: string
  data: unknown
}

/**
 * Split a Server-Sent Events stream into events. Each event is `event: name` + `data: {json}` lines, ended by a blank
 * line. Network chunks don't respect those boundaries, so text is buffered until a blank line arrives.
 * Exported for the unit test.
 */
export function createSseParser(onEvent: (e: SseEvent) => void) {
  let buffer = ''
  return (chunk: string) => {
    buffer += chunk.replace(/\r\n/g, '\n')
    let end: number
    while ((end = buffer.indexOf('\n\n')) !== -1) {
      const block = buffer.slice(0, end)
      buffer = buffer.slice(end + 2)
      let event = 'message'
      const data: string[] = []
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) event = line.slice(6).trim()
        else if (line.startsWith('data:')) data.push(line.slice(5).trimStart())
      }
      if (data.length) onEvent({ event, data: JSON.parse(data.join('\n')) })
    }
  }
}

/** The server needs a moment after Stop to save the partial answer (measured in 5.5: ~0.5 s). */
const STOP_SAVE_WAIT_MS = [400, 600, 800, 1200]

/**
 * Ask a question; the answer streams in token by token (`fetch` + a stream reader: EventSource can only send GET).
 * Stop = abort the request. The server notices the closed connection, saves the question and what was written so far
 * (marked "stopped"), and the saved messages are read back from the chat.
 */
export async function askQuestion(sessionId: number, question: string, cb: AskCallbacks, signal?: AbortSignal): Promise<{ user: ChatMessage; assistant: ChatMessage | null }> {
  let text = ''
  let done: { user: ChatMessage; assistant: ChatMessage } | null = null
  let failure: ApiError | null = null
  const parse = createSseParser(({ event, data }) => {
    const d = data as Record<string, unknown>
    if (event === 'retrieved') cb.onRetrieved?.({ sourceCount: Number(d.source_count), standaloneQuestion: String(d.standalone_question ?? question) })
    else if (event === 'token') {
      text += String(d.text)
      cb.onToken(text)
    } else if (event === 'done') done = { user: toMessage(d.user_message as ApiMessage), assistant: toMessage(d.assistant_message as ApiMessage) }
    else if (event === 'error') failure = new ApiError(503, String(d.code), String(d.message))
  })

  try {
    const response = await apiFetch('POST', `/chat/sessions/${sessionId}/messages/stream`, {
      body: { content: question },
      signal,
      headers: { Accept: 'text/event-stream' },
    })
    const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader()
    for (;;) {
      const { value, done: finished } = await reader.read()
      if (finished) break
      parse(value)
    }
  } catch (e) {
    if (!(e instanceof DOMException && e.name === 'AbortError')) throw e
    return readBackStopped(sessionId, question)
  }
  if (failure) throw failure // e.g. LLM_UNAVAILABLE: nothing was saved, the question can be asked again
  if (!done) throw new ApiError(0, 'STREAM_ENDED', 'The answer was cut off. Please ask again.')
  emitChange('chats')
  return done
}

/** After Stop: wait for the server to save, then read the question and the partial answer back. */
async function readBackStopped(sessionId: number, question: string): Promise<{ user: ChatMessage; assistant: ChatMessage | null }> {
  for (const ms of STOP_SAVE_WAIT_MS) {
    await new Promise((r) => setTimeout(r, ms))
    const s = await getSession(sessionId).catch(() => null)
    const last = s?.messages.slice(-2)
    if (last?.length === 2 && last[0]!.role === 'user' && last[0]!.content === question && last[1]!.stopped) {
      emitChange('chats')
      return { user: last[0]!, assistant: last[1]! }
    }
  }
  // Not saved (yet): show the question locally; reopening the chat shows whatever the server kept.
  return { user: { id: -Date.now(), role: 'user', content: question, sources: [], grounded: true, createdAt: new Date().toISOString() }, assistant: null }
}

/** Contracts the assistant can search (for the scope picker): analysed and in use. */
export async function listChatContracts(): Promise<{ id: number; title: string; contractType: ContractType }[]> {
  const all = await listAllContracts({ status: 'all', sortBy: 'title', order: 'asc' })
  return all.filter((c) => !['processing', 'draft'].includes(c.status)).map((c) => ({ id: c.id, title: c.title, contractType: c.contractType }))
}
