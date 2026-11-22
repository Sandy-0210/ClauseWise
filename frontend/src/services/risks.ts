import type { ContractType, RiskAssessment, RiskLevel } from '@/types'
import { api } from './api'
import { toRisk, type ApiRisk } from './mappers'

/**
 * Step 7.5 — portfolio risks on the real API:
 *   GET   /risks            every risk across your analysed contracts that are still in use (100 per request)
 *   GET   /risks/summary    the riskiest contracts (and counts for charts)
 *   PATCH /risks/{id}       review status → updateRiskStatus() in contractDetails.ts
 * The page filters, counts and cross-filters in the browser (a personal portfolio has tens of risks, not thousands).
 */

export interface PortfolioRisk extends RiskAssessment {
  contractId: number
  contractTitle: string
  contractType: ContractType
  documentId: number | null
  /** Title of the clause the risk came from, if any. */
  clauseTitle: string | null
}

export interface RiskyContract {
  id: number
  title: string
  contractType: ContractType
  riskScore: number
  riskLevel: RiskLevel
  openRisks: number
}

type ApiPortfolioRisk = ApiRisk & { contract_id: number; contract_title: string; contract_type: ContractType; document_id: number | null; clause_title: string | null }

interface ApiRiskSummary {
  riskiest_contracts: { id: number; title: string; contract_type: ContractType; risk_score: number; risk_level: RiskLevel; open_risks: number }[]
}

export async function listPortfolioRisks(): Promise<{ risks: PortfolioRisk[]; contracts: RiskyContract[] }> {
  type Page = { items: ApiPortfolioRisk[]; total_pages: number }
  const get = (page: number) => api.get<Page>('/risks', { query: { page, page_size: 100 } })
  const [first, summary] = await Promise.all([get(1), api.get<ApiRiskSummary>('/risks/summary')])
  const rest = await Promise.all(Array.from({ length: first.total_pages - 1 }, (_, i) => get(i + 2)))
  const risks = [first, ...rest].flatMap((p) => p.items).map((r) => ({
    ...toRisk(r),
    contractId: r.contract_id,
    contractTitle: r.contract_title,
    contractType: r.contract_type,
    documentId: r.document_id,
    clauseTitle: r.clause_title,
  }))
  const contracts = summary.riskiest_contracts.map((c) => ({
    id: c.id, title: c.title, contractType: c.contract_type, riskScore: c.risk_score, riskLevel: c.risk_level, openRisks: c.open_risks,
  }))
  return { risks, contracts }
}
