import { db } from '@/mocks/db'
import type { ChatMessage, ChatSession, ContractType } from '@/types'
import { advanceJobs } from './documents'
import { mockDelay } from './mockApi'
import { answerQuestion } from './mockRag'

/**
 * Chat service — mirrors /api/v1/chat in docs/api-documentation.md.
 *   GET    /chat/sessions                      listSessions
 *   POST   /chat/sessions                      createSession
 *   GET    /chat/sessions/{id}                 getSession
 *   PATCH  /chat/sessions/{id}                 renameSession / updateScope
 *   DELETE /chat/sessions/{id}                 deleteSession
 *   POST   /chat/sessions/{id}/messages/stream askQuestion (Server-Sent Events in Phase 5)
 */

const now = () => new Date().toISOString()
const nextId = (ids: number[]) => Math.max(0, ...ids) + 1 // like AUTO_INCREMENT — derived from stored data

function allMessageIds(): number[] {
  return (db.chatSessions ?? []).flatMap((s) => s.messages.map((m) => m.id))
}

/** Seed two realistic conversations the first time chat is used (answers come from the mock RAG). */
function sessions(): ChatSession[] {
  if (db.chatSessions) return db.chatSessions
  db.chatSessions = []
  const seed = (title: string, scope: ChatSession['scope'], contractIds: number[], questions: string[], hoursAgo: number) => {
    const at = new Date(Date.now() - hoursAgo * 3_600_000).toISOString()
    const messages: ChatMessage[] = []
    for (const q of questions) {
      const a = answerQuestion(q, scope, contractIds)
      messages.push({ id: nextId([...allMessageIds(), ...messages.map((m) => m.id)]), role: 'user', content: q, sources: [], grounded: true, createdAt: at })
      messages.push({ id: nextId([...allMessageIds(), ...messages.map((m) => m.id)]), role: 'assistant', content: a.content, sources: a.sources, grounded: a.grounded, feedback: null, createdAt: at })
    }
    db.chatSessions!.push({ id: nextId(db.chatSessions!.map((s) => s.id)), title, scope, contractIds, messages, createdAt: at, updatedAt: at })
  }
  seed('Office lease notice period', 'selected', [101], ['How much notice do I need to give to leave?', 'What happens if I pay rent late?'], 28)
  seed('Liability across vendors', 'all', [], ['Which contracts limit liability?'], 52)
  return db.chatSessions
}

/** Sessions, newest activity first (messages left out — the list only needs titles). */
export async function listSessions(): Promise<Omit<ChatSession, 'messages'>[]> {
  await mockDelay(250)
  advanceJobs()
  return [...sessions()].sort((a, b) => b.updatedAt.localeCompare(a.updatedAt)).map(({ messages: _m, ...rest }) => rest)
}

export async function getSession(id: number): Promise<ChatSession | null> {
  await mockDelay(300)
  const s = sessions().find((x) => x.id === id)
  return s ? structuredClone(s) : null
}

export async function createSession(input: { title: string; scope: ChatSession['scope']; contractIds: number[] }): Promise<ChatSession> {
  await mockDelay(150)
  const list = sessions()
  const session: ChatSession = { id: nextId(list.map((s) => s.id)), ...input, messages: [], createdAt: now(), updatedAt: now() }
  list.push(session)
  return structuredClone(session)
}

export async function renameSession(id: number, title: string): Promise<void> {
  await mockDelay(150)
  const s = sessions().find((x) => x.id === id)
  if (s) s.title = title.trim().slice(0, 120) || s.title
}

export async function updateScope(id: number, scope: ChatSession['scope'], contractIds: number[]): Promise<void> {
  await mockDelay(150)
  const s = sessions().find((x) => x.id === id)
  if (s) Object.assign(s, { scope, contractIds, updatedAt: now() })
}

export async function deleteSession(id: number): Promise<void> {
  await mockDelay(200)
  db.chatSessions = sessions().filter((s) => s.id !== id)
}

export async function setFeedback(sessionId: number, messageId: number, feedback: 'up' | 'down' | null): Promise<void> {
  const m = sessions().find((s) => s.id === sessionId)?.messages.find((x) => x.id === messageId)
  if (m) m.feedback = feedback
}

export interface AskCallbacks {
  /** Called once retrieval is done (the UI swaps "Searching…" for the answer). */
  onRetrieved?: (info: { sourceCount: number }) => void
  /** Called with the answer-so-far as it "streams" in, word by word. */
  onToken: (partial: string) => void
}

/**
 * Ask a question. Saves the user's message, finds the answer, streams it, then saves the reply.
 * Stopping (AbortController) keeps what was generated so far, marked as stopped — like ChatGPT.
 */
export async function askQuestion(sessionId: number, question: string, cb: AskCallbacks, signal?: AbortSignal): Promise<{ user: ChatMessage; assistant: ChatMessage | null }> {
  const s = sessions().find((x) => x.id === sessionId)
  if (!s) throw new Error('Chat not found')
  const user: ChatMessage = { id: nextId(allMessageIds()), role: 'user', content: question, sources: [], grounded: true, createdAt: now() }
  s.messages.push(user)
  s.updatedAt = now()

  await mockDelay(700) // "searching your documents" (embedding the question + vector search in Phase 5)
  const result = answerQuestion(question, s.scope, s.contractIds)
  cb.onRetrieved?.({ sourceCount: result.sources.length })

  // Simulated streaming: reveal the answer a few characters at a time. Phase 5 receives real tokens via SSE.
  const parts = result.content.match(/\S+\s*/g) ?? [result.content]
  let text = ''
  let stopped = false
  for (const part of parts) {
    if (signal?.aborted) {
      stopped = true
      break
    }
    text += part
    cb.onToken(text)
    await new Promise((r) => setTimeout(r, 18))
  }

  // Stopped before any text arrived → save no (empty) answer at all.
  if (stopped && !text.trim()) return { user, assistant: null }

  // When stopped early, only keep sources whose [n] marker actually made it into the text.
  const sources = stopped ? result.sources.filter((src) => text.includes(`[${src.index}]`)) : result.sources
  const assistant: ChatMessage = {
    id: nextId(allMessageIds()),
    role: 'assistant',
    content: text.trimEnd(),
    sources,
    grounded: result.grounded,
    stopped,
    feedback: null,
    createdAt: now(),
  }
  s.messages.push(assistant)
  s.updatedAt = now()
  return { user, assistant }
}

/** Contracts the assistant can search (for the scope picker). Phase 7: GET /contracts?fields=id,title,contract_type */
export async function listChatContracts(): Promise<{ id: number; title: string; contractType: ContractType }[]> {
  await mockDelay(150)
  advanceJobs()
  return db.contracts
    .filter((c) => !['archived', 'processing', 'draft'].includes(c.status))
    .map((c) => ({ id: c.id, title: c.title, contractType: c.contractType }))
}
