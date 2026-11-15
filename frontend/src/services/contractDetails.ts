import type { Clause, Contract, ContractDetails, ContractDocument, ExtractedEntity, RiskReviewStatus } from '@/types'
import { api, ApiError } from './api'
import { emitChange } from './changes'
import {
  toClause,
  toContract,
  toDecimalString,
  toEntity,
  toPayment,
  toReminder,
  toRisk,
  type ApiClause,
  type ApiContract,
  type ApiEntity,
  type ApiPayment,
  type ApiReminder,
  type ApiRisk,
} from './mappers'

/**
 * Step 7.5 — Contract Details on the real API:
 *   GET   /contracts/{id}           everything the page shows, in one response
 *   PATCH /contracts/{id}           your corrections (only the fields you changed)
 *   PATCH /risks/{id}               review status
 *   POST  /entities/{id}/verify     "this value is correct"
 *   PATCH /clauses/{id}             your own explanation · POST /clauses/{id}/explain  ask the AI again
 */

/** Thrown when the id doesn't exist or isn't yours (the API answers 404 for both, so nobody can probe ids). */
export class NotFoundError extends Error {
  constructor() {
    super('Contract not found')
    this.name = 'NotFoundError'
  }
}

interface ApiDocumentSummary {
  id: number
  original_filename: string
  file_size_bytes: number
  page_count: number
  is_scanned: boolean
  status: ContractDocument['status']
  uploaded_at: string
}

interface ApiDetails {
  contract: ApiContract
  executive_summary: string | null
  detailed_summary: string[]
  governing_law: string | null
  entities: ApiEntity[]
  clauses: ApiClause[]
  risks: ApiRisk[]
  payments: ApiPayment[]
  documents: ApiDocumentSummary[]
  reminders: ApiReminder[]
}

export async function getContractDetails(id: number): Promise<ContractDetails> {
  let d: ApiDetails
  try {
    d = await api.get<ApiDetails>(`/contracts/${id}`)
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) throw new NotFoundError()
    throw e
  }
  return {
    contract: toContract(d.contract),
    executiveSummary: d.executive_summary ?? '',
    detailedSummary: d.detailed_summary,
    governingLaw: d.governing_law,
    entities: d.entities.map(toEntity),
    clauses: d.clauses.map(toClause),
    risks: d.risks.map(toRisk),
    payments: d.payments.map(toPayment),
    // Page text is loaded per page when a page is opened (DocumentPreviewModal), so `pages` starts empty.
    documents: d.documents.map((x) => ({
      id: x.id,
      originalFilename: x.original_filename,
      fileSizeBytes: x.file_size_bytes,
      pageCount: x.page_count,
      isScanned: x.is_scanned,
      status: x.status,
      uploadedAt: x.uploaded_at,
      pages: [],
    })),
    reminders: d.reminders.filter((r) => r.status !== 'dismissed').map(toReminder),
  }
}

/**
 * The document the analysis was made from: the newest finished version (that's how the worker builds a contract's
 * analysis). "p. 3" chips open this document.
 */
export function analysedDocument(data: ContractDetails): ContractDocument | null {
  const done = data.documents.filter((d) => d.status === 'completed')
  return [...done].sort((a, b) => b.uploadedAt.localeCompare(a.uploadedAt) || b.id - a.id)[0] ?? data.documents[0] ?? null
}

export type ContractPatch = Partial<Pick<Contract, 'title' | 'counterparty' | 'contractType' | 'effectiveDate' | 'expiryDate' | 'noticePeriodDays' | 'contractValue' | 'autoRenewal'>>

/** Save your corrections. Only the fields in `patch` are sent; `null` clears a field that may be empty. */
export async function updateContract(id: number, patch: ContractPatch): Promise<Contract> {
  const names: Record<keyof ContractPatch, string> = {
    title: 'title',
    counterparty: 'counterparty',
    contractType: 'contract_type',
    effectiveDate: 'effective_date',
    expiryDate: 'expiry_date',
    noticePeriodDays: 'notice_period_days',
    contractValue: 'contract_value',
    autoRenewal: 'auto_renewal',
  }
  const body: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(patch) as [keyof ContractPatch, unknown][]) {
    if (value === undefined) continue
    body[names[key]] = key === 'contractValue' ? toDecimalString(value as number | null) : value
  }
  const c = toContract(await api.patch<ApiContract>(`/contracts/${id}`, body))
  emitChange('contracts') // dates and value change the dashboard, the list and the reminders
  return c
}

/** Mark a risk reviewed / accepted / dismissed / open again. → the contract's new open-risk count. */
export async function updateRiskStatus(riskId: number, reviewStatus: RiskReviewStatus): Promise<number> {
  const r = await api.patch<{ contract_open_risks: number }>(`/risks/${riskId}`, { review_status: reviewStatus })
  emitChange('risks', 'contracts')
  return r.contract_open_risks
}

/** "This value is correct" — you confirm an AI-extracted value. */
export async function verifyEntity(entityId: number): Promise<ExtractedEntity> {
  return toEntity(await api.post<ApiEntity>(`/entities/${entityId}/verify`))
}

// ---------- clauses ----------

/** Your own plain-English explanation of a clause (stored as written by you, not the AI). */
export async function saveClauseExplanation(clauseId: number, text: string): Promise<Clause> {
  return toClause(await api.patch<ApiClause>(`/clauses/${clauseId}`, { plain_english: text.trim() }))
}

/**
 * Ask the AI for a new explanation (5–20 s with llama3). The API keeps it only if every number in it appears in the
 * clause; otherwise it answers EXPLANATION_FAILED and nothing changes.
 */
export async function explainClauseAgain(clauseId: number): Promise<Clause> {
  return toClause(await api.post<ApiClause>(`/clauses/${clauseId}/explain`))
}
