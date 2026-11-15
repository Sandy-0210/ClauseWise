import { buildContractDetails } from './contractDetails'
import { db, type StoredAnalysis } from './db'
import type { Contract } from '@/types'

/**
 * Phase 1 mock analysis of a contract, built on first use. Only the mock assistant (7.6) and mock reports (7.7)
 * still read it; the real analysis comes from GET /contracts/{id}. Removed with the mock layer in 7.8.
 */
export function analysisFor(c: Contract): StoredAnalysis {
  let a = db.analyses.get(c.id)
  if (!a) {
    const { contract: _ignored, ...rest } = buildContractDetails(c)
    a = rest
    db.analyses.set(c.id, a)
  }
  return a
}
