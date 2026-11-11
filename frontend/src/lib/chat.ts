import type { ChatSession, ContractType } from '@/types'

export const MAX_QUESTION_LENGTH = 1000

export interface ScopeValue {
  scope: ChatSession['scope']
  contractIds: number[]
}

/** Short label for the scope button: "All contracts", "<title>", or "3 contracts". */
export function scopeLabel(v: ScopeValue, contracts: { id: number; title: string }[]) {
  if (v.scope === 'all') return 'All contracts'
  if (v.contractIds.length === 1) return contracts.find((c) => c.id === v.contractIds[0])?.title ?? '1 contract'
  return `${v.contractIds.length} contracts`
}

/** Starter questions (FR-6.6), tailored to one contract's type or to the whole portfolio. */
const byType: Partial<Record<ContractType, string[]>> = {
  rental: ['How much notice do I need to give to leave?', 'What is the monthly rent?', 'Does the lease renew automatically?', 'What are the risks in this lease?'],
  service: ['How much can I recover if the provider causes a loss?', 'When can the price go up?', 'Where is my data stored?', 'What are the risks in this agreement?'],
  freelance: ['When do I own the artwork?', 'When is each payment due?', 'How can this agreement be ended?', 'Summarise this contract'],
  nda: ['What counts as confidential information?', 'How long do the obligations last?', 'Can we hire their employees?', 'Summarise this contract'],
  employment: ['What is the notice period?', 'Is the non-compete enforceable?', 'Who owns work created on the job?', 'Summarise this contract'],
  loan: ['What is the EMI and interest rate?', 'Can I repay early?', 'Am I personally liable?', 'Summarise this contract'],
  partnership: ['How is revenue shared?', 'Can we use their logo?', 'Summarise this contract'],
}

const portfolio = ['Which contracts renew automatically?', 'Which contracts limit liability?', 'What are the biggest risks across my contracts?', 'Which contracts have confidentiality clauses?']

export function suggestedQuestions(singleContractType: ContractType | null): string[] {
  return (singleContractType && byType[singleContractType]) || portfolio
}

/** First question → chat title (trimmed to a readable length). */
export function titleFromQuestion(q: string) {
  const t = q.trim().replace(/\s+/g, ' ')
  return t.length > 60 ? `${t.slice(0, 57)}…` : t
}
