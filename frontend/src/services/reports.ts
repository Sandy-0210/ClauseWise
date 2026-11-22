import type { ContractReportContent, PortfolioReportContent, Report, ReportSection, RiskLevel } from '@/types'
import { api, ApiError } from './api'
import { emitChange } from './changes'
import { listAllContracts } from './contracts'

/**
 * Step 7.7 — reports on the real API (decision D9: JSON snapshots, printed to PDF by the browser):
 *   GET    /reports           listReports
 *   POST   /reports           generateReport → the server takes a snapshot of the contract (or portfolio) NOW
 *   GET    /reports/{id}      getReport
 *   DELETE /reports/{id}      deleteReport
 * A snapshot never changes when the contract does; "Regenerate" makes a new one.
 */

export const ALL_SECTIONS: ReportSection[] = ['summary', 'key_terms', 'risks', 'clauses', 'payments_dates'] // same order as the printed report

interface ApiReportRow {
  id: number
  kind: Report['kind']
  title: string
  contract_id: number | null
  generated_at: string
  risk_level: RiskLevel | null
}

type ApiReport = ApiReportRow & { content: ContractReportContent | PortfolioReportContent }

const toReport = (r: ApiReport): Report => ({ id: r.id, kind: r.kind, title: r.title, contractId: r.contract_id, generatedAt: r.generated_at, content: r.content })

export type ReportSummary = Omit<Report, 'content'> & { riskLevel: RiskLevel | null }

export async function listReports(): Promise<ReportSummary[]> {
  return (await api.get<ApiReportRow[]>('/reports')).map((r) => ({
    id: r.id, kind: r.kind, title: r.title, contractId: r.contract_id, generatedAt: r.generated_at, riskLevel: r.risk_level,
  }))
}

/** → null if it doesn't exist or isn't yours. */
export async function getReport(id: number): Promise<Report | null> {
  try {
    return toReport(await api.get<ApiReport>(`/reports/${id}`))
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null
    throw e
  }
}

/** Contracts that can be reported on: analysed ones still in use. */
export async function listReportableContracts(): Promise<{ id: number; title: string }[]> {
  const all = await listAllContracts({ status: 'all', sortBy: 'title', order: 'asc' })
  return all.filter((c) => c.riskLevel !== null && !['processing', 'draft'].includes(c.status)).map((c) => ({ id: c.id, title: c.title }))
}

/**
 * Make a report: one request, the server collects everything and stores the snapshot. `onStep` tells the page what is
 * happening (kept from Phase 1 so the page needs no change; there is just one real step).
 */
export async function generateReport(
  input: { kind: Report['kind']; contractId: number | null; sections: ReportSection[] },
  onStep?: (step: string, pct: number) => void,
): Promise<Report> {
  onStep?.(input.kind === 'contract' ? 'Collecting the contract analysis' : 'Collecting portfolio data', 30)
  const body = input.kind === 'contract' ? { kind: 'contract', contract_id: input.contractId, sections: input.sections } : { kind: 'portfolio' }
  const report = toReport(await api.post<ApiReport>('/reports', body))
  emitChange('reports')
  onStep?.('Done', 100)
  return report
}

export async function deleteReport(id: number): Promise<void> {
  await api.delete(`/reports/${id}`)
  emitChange('reports')
}
