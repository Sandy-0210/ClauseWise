import { db, emitDbChange } from '@/mocks/db'
import { contractTypeLabels, daysUntil } from '@/lib/format'
import type { Contract, ContractStatus, ContractType, RiskLevel } from '@/types'
import { advanceJobs } from './documents'
import { mockDelay } from './mockApi'

/**
 * Contracts service — mirrors GET /api/v1/contracts from docs/api-documentation.md.
 * Phase 1: filters/sorts/paginates the in-memory mock db.
 * Phase 7: builds a query string and calls the real endpoint; the server does this work.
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

function matchesStatus(c: Contract, tab: StatusTab) {
  if (tab === 'all') return c.status !== 'archived'
  if (tab === 'active') return c.status === 'active' || c.status === 'expiring_soon'
  return c.status === tab
}

/** Compare helper that always puts empty values (null) last, whichever direction we sort. */
function compare(a: Contract, b: Contract, field: SortField, order: SortOrder) {
  const va = a[field]
  const vb = b[field]
  if (va === null && vb === null) return 0
  if (va === null) return 1
  if (vb === null) return -1
  const result = typeof va === 'string' && typeof vb === 'string' ? va.localeCompare(vb) : Number(va) - Number(vb)
  return order === 'asc' ? result : -result
}

export async function listContracts(query: ContractQuery = {}): Promise<ContractListResult> {
  const {
    search = '',
    status = 'all',
    contractType = 'all',
    riskLevel = 'all',
    favoritesOnly = false,
    sortBy = 'createdAt',
    order = 'desc',
    page = 1,
    pageSize = 10,
  } = query
  await mockDelay(400)
  advanceJobs() // finish any background processing that is due (simulates the server worker)

  const q = search.trim().toLowerCase()
  // Step 1: every filter except status (so the tab counts stay meaningful).
  const filtered = db.contracts.filter(
    (c) =>
      (!q ||
        c.title.toLowerCase().includes(q) ||
        (c.counterparty ?? '').toLowerCase().includes(q) ||
        contractTypeLabels[c.contractType].toLowerCase().includes(q)) &&
      (contractType === 'all' || c.contractType === contractType) &&
      (riskLevel === 'all' || c.riskLevel === riskLevel) &&
      (!favoritesOnly || c.isFavorite),
  )

  const tabs: StatusTab[] = ['all', 'active', 'expiring_soon', 'expired', 'archived']
  const statusCounts = Object.fromEntries(tabs.map((t) => [t, filtered.filter((c) => matchesStatus(c, t)).length])) as Record<StatusTab, number>

  // Step 2: status, sort, then cut out one page.
  const rows = filtered.filter((c) => matchesStatus(c, status)).sort((a, b) => compare(a, b, sortBy, order))
  const totalPages = Math.max(1, Math.ceil(rows.length / pageSize))
  const safePage = Math.min(Math.max(1, page), totalPages)
  const items = rows.slice((safePage - 1) * pageSize, safePage * pageSize)

  return { items, total: rows.length, page: safePage, pageSize, totalPages, statusCounts }
}

/** Phase 7: POST /api/v1/contracts/{id}/favorite */
export async function toggleFavorite(id: number): Promise<boolean> {
  await mockDelay(150)
  const contract = db.contracts.find((c) => c.id === id)
  if (!contract) throw new Error('Contract not found.')
  contract.isFavorite = !contract.isFavorite
  return contract.isFavorite
}

/**
 * Phase 7: PATCH /api/v1/contracts/{id} with { status }.
 * Returns each contract's previous status so "Undo" can put it back exactly.
 */
export async function setContractsStatus(ids: number[], status: ContractStatus): Promise<Record<number, ContractStatus>> {
  await mockDelay(250)
  const previous: Record<number, ContractStatus> = {}
  for (const c of db.contracts) {
    if (ids.includes(c.id)) {
      previous[c.id] = c.status
      c.status = status
    }
  }
  return previous
}

/**
 * Status that follows from the dates: past expiry → expired, within 30 days → expiring soon.
 * The backend will compute this the same way (and refresh it daily).
 */
export function statusFromDates(c: Pick<Contract, 'expiryDate'>): ContractStatus {
  if (!c.expiryDate) return 'active'
  const days = daysUntil(c.expiryDate)
  if (days < 0) return 'expired'
  if (days <= 30) return 'expiring_soon'
  return 'active'
}

/** Phase 7: POST /api/v1/contracts/{id}/restore — un-archive and recompute status from dates. */
export async function restoreContract(id: number): Promise<void> {
  await mockDelay(250)
  const contract = db.contracts.find((c) => c.id === id)
  if (contract) contract.status = statusFromDates(contract)
}

export async function restoreContractsStatus(previous: Record<number, ContractStatus>): Promise<void> {
  await mockDelay(150)
  for (const c of db.contracts) if (previous[c.id]) c.status = previous[c.id]!
}

/** Phase 7: DELETE /api/v1/contracts/{id} (also removes documents, clauses, vectors on the server). */
export async function deleteContracts(ids: number[]): Promise<void> {
  await mockDelay(400)
  db.contracts = db.contracts.filter((c) => !ids.includes(c.id))
  db.reminders = db.reminders.filter((r) => r.contractId === null || !ids.includes(r.contractId))
  emitDbChange() // their reminders are gone → badge must update
}
