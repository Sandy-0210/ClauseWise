import { buildContractDetails } from '@/mocks/contractDetails'
import { mockActivity } from '@/mocks/activity'
import { db, emitDbChange, type ProcessingJob, type ProcessingStage } from '@/mocks/db'
import type { Contract, ContractType, RiskLevel } from '@/types'
import { analysisFor } from './contractDetails'
import { statusFromDates } from './contracts'
import { mockDelay } from './mockApi'

/**
 * Documents service — simulates the planned backend flow (docs/architecture.md § 3.1):
 *
 *   1. POST /api/v1/documents/upload   → 202 Accepted { document_id, contract_id }   (returns immediately)
 *   2. a background worker runs: extracting → chunking → embedding → analyzing → completed
 *   3. GET  /api/v1/documents/{id}/status  ← the page polls this every ~1 s
 *
 * Why not wait for the analysis inside the upload request? Analysis can take a minute;
 * HTTP requests that long time out, block the server, and leave the user staring at a spinner.
 */

export interface UploadMeta {
  title: string
  contractType: ContractType
  counterparty: string
  /** `null` = create a new contract; a number = add as a new version of that contract. */
  existingContractId: number | null
  pageCount: number
  isScanned: boolean
  sha256: string
}

export interface ProcessingStatus {
  documentId: number
  contractId: number
  stage: ProcessingStage
  /** 0–100 across the whole pipeline. */
  progress: number
  errorMessage: string | null
}

const STAGES = ['extracting', 'chunking', 'embedding', 'analyzing'] as const

/** Uploads the file, reporting progress 0–100. Cancel with an AbortController. */
export function uploadDocument(file: File, meta: UploadMeta, onProgress: (pct: number) => void, signal?: AbortSignal): Promise<{ documentId: number; contractId: number }> {
  // Pretend the network moves ~3 MB/s, so bigger files take visibly longer (0.8–4 s).
  const totalMs = Math.min(4000, Math.max(800, (file.size / 3_000_000) * 1000))
  const started = Date.now()

  return new Promise((resolve, reject) => {
    const abort = () => {
      clearInterval(timer)
      reject(new DOMException('Upload cancelled', 'AbortError'))
    }
    if (signal?.aborted) return abort()
    signal?.addEventListener('abort', abort, { once: true })

    const timer = setInterval(() => {
      const pct = Math.min(100, Math.round(((Date.now() - started) / totalMs) * 100))
      onProgress(pct)
      if (pct < 100) return
      clearInterval(timer)
      signal?.removeEventListener('abort', abort)
      resolve(createDocumentAndJob(file, meta))
    }, 100)
  })
}

function createDocumentAndJob(file: File, meta: UploadMeta) {
  let contractId = meta.existingContractId
  if (contractId === null) {
    contractId = Math.max(0, ...db.contracts.map((c) => c.id)) + 1
    const today = new Date().toISOString().slice(0, 10)
    db.contracts.unshift({
      id: contractId,
      title: meta.title,
      contractType: meta.contractType,
      status: 'processing',
      counterparty: meta.counterparty || 'Unknown party',
      effectiveDate: today,
      expiryDate: null,
      autoRenewal: null,
      noticePeriodDays: null,
      contractValue: null,
      currency: 'INR',
      riskScore: null,
      riskLevel: null,
      openRisks: 0,
      isFavorite: false,
      createdAt: today,
    })
  }
  // Next id comes from the stored data (like MySQL AUTO_INCREMENT), never from a module-level counter:
  // a counter resets whenever the module reloads, which once gave two documents the same id.
  const documentId = Math.max(9000, ...db.jobs.map((j) => j.documentId)) + 1
  const ocr = meta.isScanned
  db.jobs.push({
    documentId,
    contractId,
    isNewContract: meta.existingContractId === null,
    fileName: file.name,
    fileSizeBytes: file.size,
    pageCount: meta.pageCount,
    isScanned: meta.isScanned,
    sha256: meta.sha256,
    contractType: meta.contractType,
    startedAt: Date.now(),
    durations: { extracting: ocr ? 3500 : 1500, chunking: 1000, embedding: 1500, analyzing: 2000 },
    // A PDF with no page objects can't be parsed — the server would fail at text extraction.
    failAt: meta.pageCount === 0 ? 'extracting' : null,
    failMessage: meta.pageCount === 0 ? "We couldn't find any pages in this PDF. It may be damaged — try exporting it again." : null,
    finished: false,
  })
  mockActivity.unshift({ id: Date.now(), action: 'uploaded', message: `Uploaded ${meta.title}`, contractId, createdAt: new Date().toISOString() })
  return { documentId, contractId }
}

/** Where a job is right now, based on how long it has been running. */
function jobStatus(job: ProcessingJob): ProcessingStatus {
  const elapsed = Date.now() - job.startedAt
  const total = STAGES.reduce((sum, s) => sum + job.durations[s], 0)
  let acc = 0
  for (const stage of STAGES) {
    const end = acc + job.durations[stage]
    if (job.failAt === stage && elapsed >= end) {
      return { documentId: job.documentId, contractId: job.contractId, stage: 'failed', progress: Math.round((acc / total) * 100), errorMessage: job.failMessage }
    }
    if (elapsed < end) {
      return { documentId: job.documentId, contractId: job.contractId, stage, progress: Math.round((elapsed / total) * 100), errorMessage: null }
    }
    acc = end
  }
  return { documentId: job.documentId, contractId: job.contractId, stage: 'completed', progress: 100, errorMessage: null }
}

/** Values the "AI" extracts for a brand-new contract (Phase 6 does this for real). */
const typicalValue: Record<ContractType, number | null> = {
  rental: 600_000, service: 480_000, freelance: 150_000, employment: 1_200_000, loan: 1_000_000, partnership: 500_000, nda: null, other: null,
}

function finishJob(job: ProcessingJob, status: ProcessingStatus) {
  job.finished = true
  const c = db.contracts.find((x) => x.id === job.contractId)
  if (!c) return
  if (status.stage === 'failed') {
    if (job.isNewContract) c.status = 'draft'
    return
  }

  if (job.isNewContract) {
    // Deterministic "AI" results derived from the file hash, so the same file always gives the same analysis.
    const seed = parseInt(job.sha256.slice(0, 8), 16)
    const score = 20 + (seed % 70)
    const level: RiskLevel = score < 35 ? 'low' : score < 55 ? 'medium' : score < 75 ? 'high' : 'critical'
    const expiry = new Date()
    expiry.setDate(expiry.getDate() + 120 + (seed % 400))
    Object.assign(c, {
      expiryDate: job.contractType === 'employment' ? null : expiry.toISOString().slice(0, 10),
      noticePeriodDays: job.contractType === 'nda' ? null : 30,
      autoRenewal: job.contractType === 'rental' || job.contractType === 'service',
      contractValue: typicalValue[job.contractType],
      riskScore: score,
      riskLevel: level,
    } satisfies Partial<Contract>)
    const available = buildContractDetails({ ...c, openRisks: 99 }).risks.length
    c.openRisks = Math.min(available, { low: 0, medium: 1, high: 2, critical: 3 }[level])
    c.status = statusFromDates(c)
    db.analyses.delete(c.id) // build the analysis from the final values on first view
  }

  // Record the uploaded file on the contract's Documents tab.
  const analysis = analysisFor(c)
  const doc = {
    id: job.documentId,
    originalFilename: job.fileName,
    fileSizeBytes: job.fileSizeBytes,
    pageCount: job.pageCount,
    isScanned: job.isScanned,
    status: 'completed' as const,
    uploadedAt: new Date(job.startedAt).toISOString().slice(0, 10),
    pages: analysis.documents[0]?.pages ?? [],
  }
  if (job.isNewContract) analysis.documents = [doc]
  else analysis.documents.unshift(doc)

  mockActivity.unshift({ id: Date.now() + 1, action: 'analyzed', message: `Analysis complete: ${c.title}`, contractId: c.id, createdAt: new Date().toISOString() })
  emitDbChange() // the bell shows "Analysis complete" straight away
}

/**
 * Simulates the server's background worker: finish every job whose time is up.
 * Every mock read (dashboard, list, details, status) calls this, so processing completes
 * even if you leave the Upload page — just like a real server.
 */
export function advanceJobs() {
  for (const job of db.jobs) {
    if (job.finished) continue
    const status = jobStatus(job)
    if (status.stage === 'completed' || status.stage === 'failed') finishJob(job, status)
  }
}

/** Phase 7: GET /api/v1/documents/{id}/status */
export async function getProcessingStatus(documentId: number): Promise<ProcessingStatus> {
  advanceJobs()
  const job = db.jobs.find((j) => j.documentId === documentId)
  if (!job) throw new Error('Document not found')
  return jobStatus(job)
}

/** Phase 7: POST /api/v1/documents/{id}/reprocess */
export async function reprocessDocument(documentId: number): Promise<void> {
  const job = db.jobs.find((j) => j.documentId === documentId)
  if (!job) throw new Error('Document not found')
  job.startedAt = Date.now()
  job.finished = false
  const c = db.contracts.find((x) => x.id === job.contractId)
  if (c && job.isNewContract) c.status = 'processing'
}

/** Has this exact file (same SHA-256) been uploaded before? Returns the contract it went to. */
export function findDuplicate(sha256: string): { contractId: number; title: string } | null {
  const job = db.jobs.find((j) => j.sha256 === sha256)
  const c = job && db.contracts.find((x) => x.id === job.contractId)
  return c ? { contractId: c.id, title: c.title } : null
}

/** Contracts a new document version can be attached to (for the "Add to" dropdown). */
export function listAttachableContracts(): { id: number; title: string }[] {
  return db.contracts.filter((c) => c.status !== 'archived').map((c) => ({ id: c.id, title: c.title }))
}

// ---------- Document Management (GET /api/v1/documents, DELETE /api/v1/documents/{id}) ----------

export type DocumentRowStatus = 'completed' | 'processing' | 'failed'

/** One row on the Documents page: a file plus the contract it belongs to. */
export interface DocumentRow {
  id: number
  originalFilename: string
  fileSizeBytes: number
  pageCount: number
  isScanned: boolean
  uploadedAt: string
  status: DocumentRowStatus
  /** Pipeline stage + percentage while processing. */
  stage: ProcessingStage | null
  progress: number
  errorMessage: string | null
  contractId: number
  contractTitle: string
  contractArchived: boolean
  /** Extracted text per page (empty until processing has finished). */
  pages: { pageNumber: number; text: string }[]
  /** Deleting the last file of a contract isn't allowed — the analysis would have no source. */
  isOnlyDocument: boolean
  /** A failed upload that created its own draft contract (deleting the file removes that draft too). */
  ownsDraftContract: boolean
}

export async function listDocuments(): Promise<DocumentRow[]> {
  await mockDelay(400)
  advanceJobs()
  const rows: DocumentRow[] = []
  const pendingJobs = db.jobs.filter((j) => jobStatus(j).stage !== 'completed')
  // A brand-new contract that is still processing (or failed) shows the real uploaded file,
  // not the placeholder document generated for its mock analysis.
  const replaced = new Set(pendingJobs.filter((j) => j.isNewContract).map((j) => j.contractId))

  for (const c of db.contracts) {
    if (replaced.has(c.id)) continue
    const docs = analysisFor(c).documents
    for (const d of docs) {
      rows.push({
        id: d.id,
        originalFilename: d.originalFilename,
        fileSizeBytes: d.fileSizeBytes,
        pageCount: d.pageCount,
        isScanned: d.isScanned,
        uploadedAt: d.uploadedAt,
        status: d.status === 'completed' ? 'completed' : d.status === 'failed' ? 'failed' : 'processing',
        stage: d.status === 'completed' || d.status === 'uploaded' ? null : (d.status as ProcessingStage),
        progress: d.status === 'completed' ? 100 : 60,
        errorMessage: d.status === 'failed' ? 'Processing failed.' : null,
        contractId: c.id,
        contractTitle: c.title,
        contractArchived: c.status === 'archived',
        pages: d.status === 'completed' ? d.pages : [],
        isOnlyDocument: docs.length <= 1,
        ownsDraftContract: false,
      })
    }
  }

  for (const job of pendingJobs) {
    const c = db.contracts.find((x) => x.id === job.contractId)
    if (!c) continue
    const s = jobStatus(job)
    rows.push({
      id: job.documentId,
      originalFilename: job.fileName,
      fileSizeBytes: job.fileSizeBytes,
      pageCount: job.pageCount,
      isScanned: job.isScanned,
      uploadedAt: new Date(job.startedAt).toISOString().slice(0, 10),
      status: s.stage === 'failed' ? 'failed' : 'processing',
      stage: s.stage,
      progress: s.progress,
      errorMessage: s.errorMessage,
      contractId: c.id,
      contractTitle: c.title,
      contractArchived: c.status === 'archived',
      pages: [],
      isOnlyDocument: false,
      ownsDraftContract: job.isNewContract,
    })
  }
  return rows
}

/** Thrown when deleting would leave a contract without any source document. */
export class LastDocumentError extends Error {}

export async function deleteDocument(documentId: number): Promise<void> {
  await mockDelay(300)
  const job = db.jobs.find((j) => j.documentId === documentId)
  if (job && jobStatus(job).stage !== 'completed') {
    db.jobs = db.jobs.filter((j) => j !== job)
    if (job.isNewContract) {
      // The failed/unfinished upload created a draft contract that has nothing else in it.
      db.contracts = db.contracts.filter((c) => c.id !== job.contractId)
      db.analyses.delete(job.contractId)
    }
    return
  }
  for (const analysis of db.analyses.values()) {
    const idx = analysis.documents.findIndex((d) => d.id === documentId)
    if (idx === -1) continue
    if (analysis.documents.length <= 1) throw new LastDocumentError('This is the only document of the contract. Delete the contract instead.')
    analysis.documents.splice(idx, 1)
    db.jobs = db.jobs.filter((j) => j.documentId !== documentId)
    return
  }
  throw new Error('Document not found')
}
