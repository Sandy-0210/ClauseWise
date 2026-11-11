import type { Contract, ContractDetails, ContractType, Reminder } from '@/types'
import { mockContracts } from './contracts'
import { mockReminders } from './reminders'

/**
 * A tiny in-memory "database" shared by every mock service.
 * Archiving a contract on the Contracts page is therefore visible on the Dashboard too,
 * just like with the real MySQL database in Phase 7.
 * It resets when the browser reloads — that's expected for mock data.
 */
const favoriteIds = new Set([101, 102, 105])

/** AI analysis per contract id (clauses, risks, entities, …), built on first use. */
export type StoredAnalysis = Omit<ContractDetails, 'contract' | 'reminders'>

export type ProcessingStage = 'extracting' | 'chunking' | 'embedding' | 'analyzing' | 'completed' | 'failed'

/** Mirrors the `processing_jobs` table: one background job per uploaded document. */
export interface ProcessingJob {
  documentId: number
  contractId: number
  /** Was this upload a new contract, or a new version of an existing one? */
  isNewContract: boolean
  fileName: string
  fileSizeBytes: number
  pageCount: number
  isScanned: boolean
  sha256: string
  contractType: ContractType
  startedAt: number
  /** Simulated stage durations in ms (OCR makes extraction slower). */
  durations: Record<'extracting' | 'chunking' | 'embedding' | 'analyzing', number>
  /** Set when the job will fail (e.g. a damaged file). */
  failAt: 'extracting' | null
  failMessage: string | null
  finished: boolean
}

export const db: {
  contracts: Contract[]
  reminders: Reminder[]
  analyses: Map<number, StoredAnalysis>
  jobs: ProcessingJob[]
} = {
  contracts: mockContracts.map((c) => ({ ...c, isFavorite: favoriteIds.has(c.id) })),
  reminders: [...mockReminders],
  analyses: new Map(),
  jobs: [],
}
