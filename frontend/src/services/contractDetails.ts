import { buildContractDetails } from '@/mocks/contractDetails'
import { db, type StoredAnalysis } from '@/mocks/db'
import type { Contract, ContractDetails, Reminder, RiskReviewStatus } from '@/types'
import { statusFromDates } from './contracts'
import { advanceJobs } from './documents'
import { mockDelay } from './mockApi'

/**
 * Contract Details service.
 * Phase 7 equivalents:
 *   GET   /api/v1/contracts/{id}           (+ /clauses, /risks, /entities, /payments, /documents)
 *   PATCH /api/v1/contracts/{id}
 *   PATCH /api/v1/risks/{risk_id}
 *   PATCH /api/v1/entities/{entity_id}
 *   POST  /api/v1/reminders
 */

/** Thrown when the id doesn't exist (or, with the real API, isn't yours → 404). */
export class NotFoundError extends Error {
  constructor() {
    super('Contract not found')
    this.name = 'NotFoundError'
  }
}

function findContract(id: number): Contract {
  const c = db.contracts.find((x) => x.id === id)
  if (!c) throw new NotFoundError()
  return c
}

/** Get (or build on first use) the stored AI analysis for a contract. Exported for the upload pipeline. */
export function analysisFor(c: Contract): StoredAnalysis {
  let a = db.analyses.get(c.id)
  if (!a) {
    const { contract: _ignored, ...rest } = buildContractDetails(c)
    a = rest
    db.analyses.set(c.id, a)
  }
  return a
}

export async function getContractDetails(id: number): Promise<ContractDetails> {
  await mockDelay(500)
  advanceJobs()
  const contract = findContract(id)
  return {
    contract: { ...contract },
    ...structuredClone(analysisFor(contract)), // a copy, so the page can't accidentally edit the "database"
    reminders: db.reminders.filter((r) => r.contractId === id && r.status !== 'dismissed'),
  }
}

export type ContractPatch = Partial<Pick<Contract, 'title' | 'counterparty' | 'contractType' | 'effectiveDate' | 'expiryDate' | 'noticePeriodDays' | 'contractValue' | 'autoRenewal'>>

/** Save user corrections. Corrected values count as "verified by you". */
export async function updateContract(id: number, patch: ContractPatch): Promise<Contract> {
  await mockDelay(400)
  const c = findContract(id)
  Object.assign(c, patch)
  if (c.status !== 'archived' && c.status !== 'processing') c.status = statusFromDates(c)

  const a = analysisFor(c)
  const sync: Record<string, string | null | undefined> = {
    expiry_date: patch.expiryDate,
    effective_date: patch.effectiveDate,
    notice_period: patch.noticePeriodDays != null ? String(patch.noticePeriodDays) : undefined,
    payment_amount: patch.contractValue != null ? String(patch.contractValue) : undefined,
  }
  for (const e of a.entities) {
    const value = sync[e.entityType]
    if (value !== undefined) {
      e.normalizedValue = value
      e.userVerified = true
    }
    if (e.label === 'Counterparty' && patch.counterparty) {
      e.rawValue = patch.counterparty
      e.userVerified = true
    }
  }
  return { ...c }
}

/** Mark a risk reviewed / accepted / dismissed. Keeps the contract's open-risk count in sync (Dashboard uses it). */
export async function updateRiskStatus(contractId: number, riskId: number, reviewStatus: RiskReviewStatus): Promise<void> {
  await mockDelay(200)
  const c = findContract(contractId)
  const a = analysisFor(c)
  const risk = a.risks.find((r) => r.id === riskId)
  if (!risk) throw new Error('Risk not found')
  risk.reviewStatus = reviewStatus
  c.openRisks = a.risks.filter((r) => r.reviewStatus === 'open').length
}

/** "This value is correct" — the user confirms an AI-extracted value. */
export async function verifyEntity(contractId: number, entityId: number): Promise<void> {
  await mockDelay(150)
  const entity = analysisFor(findContract(contractId)).entities.find((e) => e.id === entityId)
  if (entity) entity.userVerified = true
}

export async function createReminder(input: Omit<Reminder, 'id' | 'status' | 'source'>): Promise<Reminder> {
  await mockDelay(300)
  const reminder: Reminder = { ...input, id: Math.max(0, ...db.reminders.map((r) => r.id)) + 1, status: 'pending', source: 'manual' }
  db.reminders.push(reminder)
  return reminder
}
