import { daysUntil } from '@/lib/format'
import type { Contract, ContractStatus, ContractType, RiskLevel } from '@/types'
import { api } from './api'
import { emitChange } from './changes'
import { toContract, type ApiContract } from './mappers'

/**
 * Step 7.3 — contracts on the real API:
 *   GET  /contracts?search=&status=&contract_type=&risk_level=&favorites_only=&sort_by=&order=&page=&page_size=
 *   POST /contracts/{id}/favorite · /archive · /restore
 *   POST /contracts/bulk { ids, action: archive | restore | delete }
 * The SERVER filters, sorts, pages and counts the tabs; the page just shows what comes back.
 */

/** Tabs on the page. "all" = everything except archived. */
export type StatusTab = 'all' | 'active' | 'expiring_soon' | 'expired' | 'archived'
export type SortField = 'createdAt' | 'title' | 'expiryDate' | 'riskScore' | 'contractValue'
export type SortOrder = 'asc' | 'desc'

export interface ContractQuery {
  search?: string
  status?: StatusTab
  contractType?: ContractType | 'all'
  riskLevel?: RiskLevel | 'all'
  favoritesOnly?: boolean
  sortBy?: SortField
  order?: SortOrder
  page?: number
  pageSize?: number
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export interface ContractListResult extends Page<Contract> {
  /** How many contracts each status tab would show (ignoring the status filter itself). */
  statusCounts: Record<StatusTab, number>
}

interface ApiContractPage {
  items: ApiContract[]
  total: number
  page: number
  page_size: number
  total_pages: number
  status_counts: Record<StatusTab, number>
}

const SORT_PARAM: Record<SortField, string> = {
  createdAt: 'created_at',
  title: 'title',
  expiryDate: 'expiry_date',
  riskScore: 'risk_score',
  contractValue: 'contract_value',
}

/** The API's limit per page. */
export const MAX_PAGE_SIZE = 100

export async function listContracts(query: ContractQuery = {}): Promise<ContractListResult> {
  const r = await api.get<ApiContractPage>('/contracts', {
    query: {
      search: query.search?.trim(),
      status: query.status ?? 'all',
      contract_type: query.contractType === 'all' ? undefined : query.contractType,
      risk_level: query.riskLevel === 'all' ? undefined : query.riskLevel,
      favorites_only: query.favoritesOnly || undefined,
      sort_by: SORT_PARAM[query.sortBy ?? 'createdAt'],
      order: query.order ?? 'desc',
      page: query.page ?? 1,
      page_size: Math.min(query.pageSize ?? 10, MAX_PAGE_SIZE),
    },
  })
  return {
    items: r.items.map(toContract),
    total: r.total,
    page: r.page,
    pageSize: r.page_size,
    totalPages: r.total_pages,
    statusCounts: r.status_counts,
  }
}

/** Every matching contract, page by page (the CSV export). The API sends at most 100 at a time. */
export async function listAllContracts(query: ContractQuery = {}): Promise<Contract[]> {
  const first = await listContracts({ ...query, page: 1, pageSize: MAX_PAGE_SIZE })
  const rest = await Promise.all(
    Array.from({ length: first.totalPages - 1 }, (_, i) => listContracts({ ...query, page: i + 2, pageSize: MAX_PAGE_SIZE })),
  )
  return [first, ...rest].flatMap((p) => p.items)
}

/** → the new value (favourite or not). */
export async function toggleFavorite(id: number): Promise<boolean> {
  const r = await api.post<{ id: number; is_favorite: boolean }>(`/contracts/${id}/favorite`)
  emitChange('contracts')
  return r.is_favorite
}

async function bulk(ids: number[], action: 'archive' | 'restore' | 'delete'): Promise<number> {
  const r = await api.post<{ affected: number }>('/contracts/bulk', { ids, action })
  emitChange('contracts')
  return r.affected
}

/** Archive: hidden from "All", kept with everything in it. Undo with restoreContracts(ids). */
export const archiveContracts = (ids: number[]) => bulk(ids, 'archive')

/** Un-archive: the API works the status out again from the dates. */
export const restoreContracts = (ids: number[]) => bulk(ids, 'restore')

export async function restoreContract(id: number): Promise<Contract> {
  const c = toContract(await api.post<ApiContract>(`/contracts/${id}/restore`))
  emitChange('contracts')
  return c
}

/** For good: the API also removes the documents, files, analysis, vectors and reminders. */
export const deleteContracts = (ids: number[]) => bulk(ids, 'delete')

/**
 * Status that follows from the dates: past expiry → expired, within 30 days → expiring soon. The API computes it the
 * same way; this copy is used by the Phase 1 mock services that are still in use until steps 7.4–7.7.
 */
export function statusFromDates(c: Pick<Contract, 'expiryDate'>): ContractStatus {
  if (!c.expiryDate) return 'active'
  const days = daysUntil(c.expiryDate)
  if (days < 0) return 'expired'
  if (days <= 30) return 'expiring_soon'
  return 'active'
}

// ---------- compare (step 7.5) ----------

export interface ComparisonRow {
  aspect: string
  a: string
  b: string
  same: boolean
}

export interface Comparison {
  a: { id: number; title: string }
  b: { id: number; title: string }
  rows: ComparisonRow[]
  /** The aspects whose values differ. */
  differences: string[]
}

/**
 * Two contracts side by side: the facts the analysis found (and you corrected), which kinds of clauses each has and
 * which risks. Pure facts from the database — no AI, so it's instant and exact. `POST /contracts/compare`.
 */
export async function compareContracts(aId: number, bId: number): Promise<Comparison> {
  const r = await api.post<{ contract_a: { id: number; title: string }; contract_b: { id: number; title: string }; rows: ComparisonRow[]; differences: string[] }>(
    '/contracts/compare',
    { contract_a_id: aId, contract_b_id: bId },
  )
  return { a: r.contract_a, b: r.contract_b, rows: r.rows, differences: r.differences }
}

// ---------- search by meaning (step 7.6) ----------

export interface SearchHit {
  contractId: number
  contractTitle: string
  contractType: ContractType
  documentId: number
  pageNumber: number
  /** The best matching passage of this contract. */
  snippet: string
  /** Similarity 0–1 of that passage. */
  score: number
  /** How many passages of this contract matched. */
  matches: number
}

/**
 * Search the TEXT of your contracts by meaning ("can I leave early?" also finds "lock-in" and "termination"): the
 * question is turned into an embedding and compared with every passage (Phase 5). Each contract appears once, with
 * its best passage. `GET /contracts/search/semantic`.
 */
export async function searchByMeaning(query: string, limit = 20): Promise<SearchHit[]> {
  const r = await api.get<{ results: { contract_id: number; contract_title: string; contract_type: ContractType; document_id: number; page_number: number; snippet: string; score: number; matches: number }[] }>(
    '/contracts/search/semantic',
    { query: { q: query.trim(), limit } },
  )
  return r.results.map((h) => ({
    contractId: h.contract_id, contractTitle: h.contract_title, contractType: h.contract_type, documentId: h.document_id,
    pageNumber: h.page_number, snippet: h.snippet, score: h.score, matches: h.matches,
  }))
}
