import { db } from '@/mocks/db'
import { formatDate } from '@/lib/format'
import type { ChatSource, Contract } from '@/types'
import { analysisFor } from './contractDetails'

/**
 * MOCK RAG — a stand-in for Phase 5, built so the UI and the data flow are already right.
 *
 *            Phase 1 (this file)                    Phase 5 (real)
 *  chunks    clauses / key terms / risks            ~900-char passages from the PDF text
 *  match     keyword overlap + synonyms             embeddings + cosine similarity (ChromaDB)
 *  answer    stitched from the matched passages     an LLM writing from the retrieved passages
 *
 * What stays the same (and is what matters for trust):
 *   1. Only search contracts the user chose (the "scope") — never anything else.
 *   2. If nothing is relevant enough, say so instead of guessing (the relevance threshold).
 *   3. Every statement carries a citation [n] → document + page + the exact passage.
 */

interface Chunk {
  contract: Contract
  kind: 'clause' | 'term' | 'payment'
  title: string
  /** Searchable text. */
  text: string
  /** The sentence used in the answer when this chunk wins. */
  answer: string
  snippet: string
  pageNumber: number
  documentId: number | null
  fileName: string
}

export interface RagAnswer {
  content: string
  sources: ChatSource[]
  grounded: boolean
}

// --- text helpers ------------------------------------------------------------------------------

const STOPWORDS = new Set(
  'a an the is are was were be been do does did i me my we our you your it its this that these those of to in on for with at by from as and or if how what when where which who whom why can could should would will shall may might must much many any all there their them they he she his her about into than then so not no yes have has had give need tell me please contract contracts agreement agreements document documents explain explained clause clauses section mean means meaning happen happens say says regarding'.split(
    ' ',
  ),
)

/** Very small "stemmer": renewals → renewal, paying → pay. Real systems don't need this — embeddings handle it. */
function stem(word: string) {
  if (word.length > 5 && word.endsWith('ing')) return word.slice(0, -3)
  if (word.length > 4 && word.endsWith('ed')) return word.slice(0, -2)
  if (word.length > 4 && word.endsWith('es')) return word.slice(0, -2)
  if (word.length > 3 && word.endsWith('s')) return word.slice(0, -1)
  return word
}

export function tokens(text: string): string[] {
  return text
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter((w) => w.length > 1 && !STOPWORDS.has(w))
    .map(stem)
}

/**
 * Hand-written synonyms so "How do I get out of the lease?" finds the termination clause.
 * This list is exactly the problem embeddings solve: they know "leave" ≈ "terminate" without being told.
 */
const SYNONYMS: Record<string, string[]> = {
  leave: ['terminat', 'termination', 'notice', 'vacat'],
  exit: ['terminat', 'termination', 'notice'],
  end: ['terminat', 'termination', 'expiry', 'expir'],
  cancel: ['terminat', 'termination', 'renewal', 'notice'],
  quit: ['terminat', 'termination', 'notice'],
  terminat: ['termination', 'notice'],
  notice: ['notice', 'terminat'],
  renew: ['renewal', 'renew', 'automatic'],
  renewal: ['renew', 'automatic'],
  automatically: ['automatic', 'renew'],
  expire: ['expiry', 'expir', 'end'],
  expir: ['expiry', 'end'], // stemmed form of "expires"
  terminate: ['termination', 'notice'],
  termination: ['terminat', 'notice'],
  compet: ['compet', 'competing'], // stemmed form of "competes"
  expiry: ['expir', 'end'],
  pay: ['payment', 'fee', 'rent', 'invoice', 'payable'],
  payment: ['pay', 'fee', 'rent', 'invoice', 'payable'],
  cost: ['fee', 'payment', 'rent', 'price'],
  rent: ['rent', 'payment'],
  fee: ['fee', 'payment', 'invoice'],
  late: ['delay', 'interest', 'late'],
  deposit: ['deposit', 'security'],
  liability: ['liability', 'liable', 'limit', 'indemnif', 'guarantee'],
  liable: ['liability', 'limit'],
  limit: ['liability', 'limit', 'cap'],
  indemnity: ['indemnif', 'indemnity', 'hold'],
  confidential: ['confidential', 'confidentiality', 'disclose'],
  confidentiality: ['confidential', 'disclose'],
  secret: ['confidential', 'disclose'],
  nda: ['confidential', 'disclose'],
  law: ['governing', 'law', 'jurisdiction'],
  court: ['jurisdiction', 'court', 'arbitration'],
  dispute: ['arbitration', 'dispute', 'court'],
  own: ['intellectual', 'property', 'ownership', 'vest'],
  ownership: ['intellectual', 'property', 'vest'],
  copyright: ['intellectual', 'property'],
  ip: ['intellectual', 'property'],
  compete: ['compet', 'competing'],
  salary: ['compensation', 'salary', 'ctc'],
  repair: ['repair', 'maintenance'],
  data: ['data', 'confidential', 'processor'],
  hire: ['solicit', 'hire', 'employee'],
  interest: ['interest', 'rate'],
  emi: ['emi', 'instalment', 'loan'],
  repay: ['prepay', 'early', 'paying'],
  personally: ['personal', 'guarant'],
  long: ['period', 'year', 'survive', 'month'],
  last: ['survive', 'period', 'year'],
}

function expand(terms: string[]): Map<string, number> {
  // weight 1 for the user's own words, 0.6 for synonyms
  const out = new Map<string, number>()
  for (const t of terms) {
    out.set(t, 1)
    for (const s of SYNONYMS[t] ?? []) if (!out.has(s)) out.set(s, 0.6)
  }
  return out
}

/** Does this word (or a prefix-match of it) appear in the chunk's words? */
const has = (words: string[], term: string) => words.some((w) => w.startsWith(term))

/**
 * Coverage: what share of the QUESTION's own key words this chunk accounts for (directly or via a synonym).
 * Without it, "What is the CEO's salary?" matched an employee's salary clause on the word "salary"
 * alone and confidently answered the wrong question. Low coverage → we decline instead.
 */
function coverage(chunk: Chunk, questionTerms: string[]): number {
  if (questionTerms.length === 0) return 0
  const words = tokens(`${chunk.title} ${chunk.text}`)
  const covered = questionTerms.filter((t) => has(words, t) || (SYNONYMS[t] ?? []).some((syn) => has(words, syn)))
  return covered.length / questionTerms.length
}

const MIN_COVERAGE = 0.6

function score(chunk: Chunk, query: Map<string, number>): number {
  const titleTokens = new Set(tokens(chunk.title))
  const bodyTokens = tokens(chunk.text)
  let s = 0
  for (const [term, weight] of query) {
    // prefix match lets "terminat" match "termination" / "terminate"
    const inBody = bodyTokens.some((w) => w.startsWith(term))
    const inTitle = [...titleTokens].some((w) => w.startsWith(term))
    if (inBody) s += weight
    if (inTitle) s += weight // titles count double
  }
  return s
}

// --- building the searchable chunks -------------------------------------------------------------

/** Contracts the assistant may read for this scope. Never archived, processing, or failed ones. */
export function contractsInScope(scope: 'all' | 'selected', contractIds: number[]): Contract[] {
  return db.contracts.filter(
    (c) => !['archived', 'processing', 'draft'].includes(c.status) && (scope === 'all' || contractIds.includes(c.id)),
  )
}

function chunksFor(contract: Contract): Chunk[] {
  const a = analysisFor(contract)
  const doc = a.documents[0]
  const base = { contract, documentId: doc?.id ?? null, fileName: doc?.originalFilename ?? 'contract.pdf' }
  const chunks: Chunk[] = a.clauses.map((cl) => ({
    ...base,
    kind: 'clause',
    title: cl.title,
    text: `${cl.title} ${cl.clauseType.replace('_', ' ')} ${cl.originalText} ${cl.plainEnglish ?? ''}`,
    answer: cl.plainEnglish ?? cl.originalText,
    snippet: cl.originalText,
    pageNumber: cl.pageNumber,
  }))
  for (const e of a.entities) {
    if (e.entityType === 'party') continue
    const value = e.entityType.endsWith('_date') && e.normalizedValue ? formatDate(e.normalizedValue) : e.rawValue
    chunks.push({ ...base, kind: 'term', title: e.label, text: `${e.label} ${e.entityType.replace('_', ' ')} ${e.rawValue}`, answer: `The ${e.label.toLowerCase()} is **${value}**.`, snippet: `${e.label}: ${e.rawValue}`, pageNumber: e.pageNumber })
  }
  for (const p of a.payments) {
    const amount = `₹${Math.round(p.amount).toLocaleString('en-IN')}`
    chunks.push({ ...base, kind: 'payment', title: p.description, text: `${p.description} payment ${p.dueRule ?? ''} ${amount}`, answer: `${p.description}: **${amount}**${p.dueRule ? ` — ${p.dueRule.toLowerCase()}` : ''}.`, snippet: `${p.description} — ${amount}.${p.dueRule ? ` ${p.dueRule}.` : ''}`, pageNumber: p.pageNumber })
  }
  return chunks
}

const RELEVANCE_THRESHOLD = 1.6 // below this we refuse to answer (Phase 5: cosine similarity ≈ 0.35)

const toSource = (c: Chunk, index: number, s: number): ChatSource => ({
  index,
  contractId: c.contract.id,
  contractTitle: c.contract.title,
  documentId: c.documentId,
  fileName: c.fileName,
  pageNumber: c.pageNumber,
  snippet: c.snippet.length > 220 ? `${c.snippet.slice(0, 217)}…` : c.snippet,
  score: Math.min(0.99, s / 6),
})

export const NOT_FOUND_ANSWER =
  "I couldn't find anything about that in the selected documents, so I won't guess. Try rephrasing, or widen the scope to more contracts."

// --- answering ------------------------------------------------------------------------------------

export function answerQuestion(question: string, scope: 'all' | 'selected', contractIds: number[]): RagAnswer {
  const contracts = contractsInScope(scope, contractIds)
  if (contracts.length === 0) return { content: 'There are no analysed contracts in this chat’s scope yet. Choose contracts with the scope button above.', sources: [], grounded: false }
  const q = question.toLowerCase()

  // Intent 1: "summarise" — use the stored AI summary (single contract only).
  if (/summar|overview|what is this (contract|agreement)|explain (this|the) (contract|agreement)/.test(q) && contracts.length === 1) {
    const c = contracts[0]!
    const a = analysisFor(c)
    const doc = a.documents[0]
    return {
      content: `Here's a short summary of **${c.title}**: ${a.executiveSummary} [1]`,
      sources: [{ index: 1, contractId: c.id, contractTitle: c.title, documentId: doc?.id ?? null, fileName: doc?.originalFilename ?? '', pageNumber: 1, snippet: (doc?.pages[0]?.text ?? '').slice(0, 220), score: 0.9 }],
      grounded: true,
    }
  }

  // Intent 2: "risks" — list the open AI-flagged risks with their pages.
  if (/\brisk|danger|watch out|red flag|concern|worr/.test(q)) {
    const items = contracts.flatMap((c) => analysisFor(c).risks.filter((r) => r.reviewStatus === 'open').map((r) => ({ c, r })))
    if (items.length === 0) return { content: 'No open risks were flagged in the selected contracts. That isn’t a guarantee — it’s still worth reading the key clauses.', sources: [], grounded: true }
    const order = { critical: 0, high: 1, medium: 2, low: 3 }
    const top = items.sort((x, y) => order[x.r.severity] - order[y.r.severity]).slice(0, 4)
    const lines = top.map(({ c, r }, i) => `- **${r.title}** (${r.severity}${contracts.length > 1 ? `, ${c.title}` : ''}): ${r.explanation} [${i + 1}]`)
    const sources = top.map(({ c, r }, i) => {
      const doc = analysisFor(c).documents[0]
      return { index: i + 1, contractId: c.id, contractTitle: c.title, documentId: doc?.id ?? null, fileName: doc?.originalFilename ?? '', pageNumber: r.pageNumber, snippet: r.explanation, score: 0.8 }
    })
    return { content: `Here are the most important potential risks I found:\n${lines.join('\n')}\n\nThis is preliminary AI assistance, not legal advice.`, sources, grounded: true }
  }

  // Intent 3: general question — retrieve the best-matching passages.
  const questionTerms = [...new Set(tokens(question))]
  const query = expand(questionTerms)
  if (query.size === 0) return { content: 'Could you ask a more specific question? For example: “What is the notice period?”', sources: [], grounded: false }

  const ranked = contracts
    .flatMap(chunksFor)
    .map((chunk) => ({ chunk, s: score(chunk, query) }))
    // Two gates: relevant enough overall AND covers most of what was actually asked.
    .filter((x) => x.s >= RELEVANCE_THRESHOLD && coverage(x.chunk, questionTerms) >= MIN_COVERAGE)
    .sort((a, b) => b.s - a.s)

  if (ranked.length === 0) return { content: NOT_FOUND_ANSWER, sources: [], grounded: false }

  const best = ranked[0]!.s
  const strong = ranked.filter((x) => x.s >= best * 0.7)

  // Several contracts in scope and good matches in more than one → answer per contract.
  const perContract = new Map<number, (typeof ranked)[number]>()
  for (const x of strong) if (!perContract.has(x.chunk.contract.id)) perContract.set(x.chunk.contract.id, x)
  if (contracts.length > 1 && perContract.size > 1) {
    const picks = [...perContract.values()].slice(0, 5)
    const lines = picks.map((x, i) => `- **${x.chunk.contract.title}** — ${x.chunk.title}: ${x.chunk.answer} [${i + 1}]`)
    return {
      content: `I found this in ${picks.length} contracts:\n${lines.join('\n')}`,
      sources: picks.map((x, i) => toSource(x.chunk, i + 1, x.s)),
      grounded: true,
    }
  }

  // Otherwise: the best passage, plus a second one from a different clause if it's also strong.
  const first = ranked[0]!
  const second = strong.find((x) => x !== first && x.chunk.contract.id === first.chunk.contract.id && x.chunk.title !== first.chunk.title)
  let content = `${first.chunk.answer} [1]`
  if (contracts.length > 1) content = `In **${first.chunk.contract.title}**: ${content}`
  const sources = [toSource(first.chunk, 1, first.s)]
  if (second) {
    content += `\n\nRelated: ${second.chunk.answer} [2]`
    sources.push(toSource(second.chunk, 2, second.s))
  }
  return { content, sources, grounded: true }
}
