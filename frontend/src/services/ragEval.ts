import { answerQuestion } from './mockRag'

/**
 * A small RAG evaluation set — the seed of the Phase 5 evaluation (docs/rag-workflow.md § 6).
 *
 * Each case says what a correct assistant must do:
 *   { page: n }  answer, citing page n            (retrieval hit)
 *   'any'        answer with at least one source
 *   'refuse'     say "not in the documents"       (no hallucination)
 *
 * Run it in development from the browser console:  runRagEval()
 * Phase 8 moves this into an automated test (Vitest), and Phase 5 reuses the same questions
 * against the real embeddings + LLM pipeline to compare quality.
 */
type Expect = { page: number } | 'any' | 'refuse'
type Case = [question: string, scope: 'all' | 'selected', contractIds: number[], expect: Expect]

export const RAG_CASES: Case[] = [
  ['How much notice do I need to give to leave?', 'selected', [101], { page: 4 }],
  ['What is the monthly rent?', 'selected', [101], { page: 2 }],
  ['What happens if I pay rent late?', 'selected', [101], { page: 2 }],
  ['Does the lease renew automatically?', 'selected', [101], { page: 3 }],
  ['When does this lease end?', 'selected', [101], 'any'],
  ['Where is the security deposit refunded?', 'selected', [101], { page: 2 }],
  ['Explain the "Rent and late payment" clause and what it means for me', 'selected', [101], { page: 2 }],
  ['How much can I recover if the provider causes a loss?', 'selected', [102], { page: 6 }],
  ['When can the price go up?', 'selected', [102], { page: 3 }],
  ['Where is my data stored?', 'selected', [102], { page: 7 }],
  ['When do I own the artwork?', 'selected', [103], { page: 3 }],
  ['What counts as confidential information?', 'selected', [104], { page: 1 }],
  ['How long do the obligations last?', 'selected', [104], { page: 2 }],
  ['Can we hire their employees?', 'selected', [104], { page: 2 }],
  ['Is the non-compete enforceable?', 'selected', [105], { page: 4 }],
  ['Can I repay early?', 'selected', [107], { page: 3 }],
  ['Am I personally liable?', 'selected', [107], { page: 4 }],
  ['Which contracts limit liability?', 'all', [], 'any'],
  ['Which contracts renew automatically?', 'all', [], 'any'],
  // Must refuse: the answer is not in the selected documents.
  ["What is the CEO's salary?", 'all', [], 'refuse'],
  ['Who won the cricket match yesterday?', 'all', [], 'refuse'],
  ['What is the monthly rent?', 'selected', [104], 'refuse'],
  ['What is the parking allocation?', 'selected', [101], 'refuse'],
  ['Is there a pet policy?', 'selected', [101], 'refuse'],
]

export function runRagEval() {
  const results = RAG_CASES.map(([question, scope, ids, expect]) => {
    const a = answerQuestion(question, scope, ids)
    const pass =
      expect === 'refuse' ? !a.grounded : expect === 'any' ? a.grounded && a.sources.length > 0 : a.grounded && a.sources.some((s) => s.pageNumber === expect.page)
    return { pass, question, expected: typeof expect === 'object' ? `page ${expect.page}` : expect, got: a.grounded ? `page ${a.sources[0]?.pageNumber ?? '-'}` : 'refused' }
  })
  const passed = results.filter((r) => r.pass).length
  console.table(results)
  console.info(`RAG eval: ${passed}/${results.length} passed`)
  return { passed, total: results.length, failures: results.filter((r) => !r.pass) }
}
