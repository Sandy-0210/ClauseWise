import { db } from '@/mocks/db'
import type { ContractType, RiskAssessment, RiskLevel } from '@/types'
import { analysisFor } from './contractDetails'
import { advanceJobs } from './documents'
import { mockDelay } from './mockApi'

/**
 * Portfolio risk service — mirrors the planned endpoints:
 *   GET   /api/v1/risks            all risks across the user's contracts (filters applied server-side in Phase 7)
 *   GET   /api/v1/risks/summary    counts for the charts
 *   PATCH /api/v1/risks/{id}       review status  → reuse updateRiskStatus() from contractDetails.ts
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

export async function listPortfolioRisks(): Promise<{ risks: PortfolioRisk[]; contracts: RiskyContract[] }> {
  await mockDelay(450)
  advanceJobs()
  // Only contracts with a finished analysis that are still in use.
  const analysed = db.contracts.filter((c) => c.riskLevel && c.riskScore !== null && !['archived', 'processing', 'draft'].includes(c.status))

  const risks: PortfolioRisk[] = analysed.flatMap((c) => {
    const a = analysisFor(c)
    const clauseTitle = new Map(a.clauses.map((cl) => [cl.id, cl.title]))
    return a.risks.map((r) => ({
      ...r,
      contractId: c.id,
      contractTitle: c.title,
      contractType: c.contractType,
      documentId: a.documents[0]?.id ?? null,
      clauseTitle: r.clauseId ? (clauseTitle.get(r.clauseId) ?? null) : null,
    }))
  })

  const contracts: RiskyContract[] = analysed
    .map((c) => ({ id: c.id, title: c.title, contractType: c.contractType, riskScore: c.riskScore!, riskLevel: c.riskLevel!, openRisks: c.openRisks }))
    .sort((a, b) => b.riskScore - a.riskScore)

  return { risks: structuredClone(risks), contracts }
}
