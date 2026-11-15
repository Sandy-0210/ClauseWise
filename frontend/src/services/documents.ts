import { accessTokenForUpload, api, apiFetch, ApiError, NETWORK_ERROR, refreshSession, toApiError } from './api'
import { emitChange } from './changes'
import { listAllContracts } from './contracts'
import type { ContractType } from '@/types'

/**
 * Step 7.4 — uploads and documents on the real API (docs/architecture.md § 3.1):
 *
 *   1. POST /documents/upload            → 202 Accepted { document_id, contract_id }  (returns at once)
 *   2. the worker: extracting → chunking → embedding → analyzing (~30–70 s with llama3) → completed | failed
 *   3. GET  /documents/{id}/status       ← the Upload page asks every second
 *
 *   GET /documents · /documents/{id}/pages/{n} · /documents/{id}/file · POST /documents/{id}/reprocess · DELETE
 *
 * Why not wait for the analysis inside the upload request? It can take a minute; requests that long time out,
 * tie up the server, and leave the user staring at a spinner.
 */

export type ProcessingStage = 'extracting' | 'chunking' | 'embedding' | 'analyzing' | 'completed' | 'failed'

export interface UploadMeta {
  title: string
  contractType: ContractType
  counterparty: string
  /** `null` = create a new contract; a number = add as a new version of that contract. */
  existingContractId: number | null
}

export interface ProcessingStatus {
  documentId: number
  contractId: number
  stage: ProcessingStage
  /** 0–100 across the whole pipeline. */
  progress: number
  errorMessage: string | null
  /** When it failed: the step it stopped at (shown on the pipeline). */
  failedAt?: Exclude<ProcessingStage, 'completed' | 'failed'> | null
  /** Finished, but with a note (e.g. the text is ready but the AI analysis couldn't be completed). */
  note?: string | null
}

/** The exact same file was uploaded before (the API compares SHA-256 fingerprints). */
export class DuplicateFileError extends Error {
  contractId: number
  constructor(message: string, contractId: number) {
    super(message)
    this.name = 'DuplicateFileError'
    this.contractId = contractId
  }
}

/**
 * Upload with a progress bar. `fetch` can't report upload progress yet, so this one request uses XMLHttpRequest
 * (its `upload.onprogress` event). Like every other request it sends the access token, and asks for a new one once
 * if it has expired. Cancel with an AbortController.
 */
export async function uploadDocument(file: File, meta: UploadMeta, onProgress: (pct: number) => void, signal?: AbortSignal): Promise<{ documentId: number; contractId: number }> {
  const form = new FormData()
  form.append('file', file)
  if (meta.existingContractId !== null) form.append('contract_id', String(meta.existingContractId))
  else {
    form.append('title', meta.title)
    form.append('contract_type', meta.contractType)
    if (meta.counterparty.trim()) form.append('counterparty', meta.counterparty.trim())
  }

  const send = () =>
    new Promise<XMLHttpRequest>((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', '/api/v1/documents/upload')
      const token = accessTokenForUpload()
      if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`)
      xhr.setRequestHeader('Accept', 'application/json')
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((e.loaded / e.total) * 100))
      xhr.onload = () => resolve(xhr)
      xhr.onerror = () => reject(new ApiError(0, 'NETWORK_ERROR', NETWORK_ERROR))
      xhr.onabort = () => reject(new DOMException('Upload cancelled', 'AbortError'))
      if (signal?.aborted) return xhr.abort()
      signal?.addEventListener('abort', () => xhr.abort(), { once: true })
      xhr.send(form)
    })

  let xhr = await send()
  if (xhr.status === 401 && (await refreshSession()) === 'ok') {
    onProgress(0)
    xhr = await send()
  }
  if (xhr.status < 200 || xhr.status >= 300) {
    const headers = new Headers({ 'Content-Type': 'application/json', 'X-Request-ID': xhr.getResponseHeader('X-Request-ID') ?? '' })
    const err = await toApiError(new Response(xhr.responseText || null, { status: xhr.status, headers }))
    if (err.code === 'DUPLICATE_FILE') throw new DuplicateFileError(err.message, (err.details as { contract_id: number }).contract_id)
    throw err
  }
  const body = JSON.parse(xhr.responseText) as { document_id: number; contract_id: number }
  emitChange('documents') // a new contract (or version) exists
  return { documentId: body.document_id, contractId: body.contract_id }
}

interface ApiStatus {
  document_id: number
  contract_id: number
  status: 'uploaded' | 'extracting' | 'chunking' | 'embedding' | 'analyzing' | 'completed' | 'failed'
  stage: 'extracting' | 'chunking' | 'embedding' | 'analyzing' | null
  progress: number
  error_message: string | null
}

function toStatus(s: ApiStatus): ProcessingStatus {
  // "uploaded" = waiting in the queue for the worker: shown as the first step at 0 %.
  const stage: ProcessingStage = s.status === 'uploaded' ? 'extracting' : s.status
  return {
    documentId: s.document_id,
    contractId: s.contract_id,
    stage,
    progress: s.progress,
    errorMessage: s.status === 'failed' ? s.error_message : null,
    failedAt: s.status === 'failed' ? (s.stage ?? 'extracting') : null,
    note: s.status === 'completed' ? s.error_message : null,
  }
}

export async function getProcessingStatus(documentId: number): Promise<ProcessingStatus> {
  const status = toStatus(await api.get<ApiStatus>(`/documents/${documentId}/status`))
  // Finished: the contract, its risks and reminders changed — every screen showing them reloads.
  if (status.stage === 'completed' || status.stage === 'failed') emitChange('documents')
  return status
}

/** "Try again" for a failed document. */
export async function reprocessDocument(documentId: number): Promise<void> {
  await api.post(`/documents/${documentId}/reprocess`)
  emitChange('documents')
}

/** Contracts a new document version can be attached to (for the "Add to" dropdown). */
export async function listAttachableContracts(): Promise<{ id: number; title: string }[]> {
  return (await listAllContracts({ status: 'all', sortBy: 'title', order: 'asc' })).map((c) => ({ id: c.id, title: c.title }))
}

// ---------- Document Management ----------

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
  /** Pipeline stage while processing. */
  stage: ProcessingStage | null
  progress: number
  errorMessage: string | null
  contractId: number
  contractTitle: string
  /** Deleting the last file of a contract isn't allowed — the analysis would have no source. */
  isOnlyDocument: boolean
  /** A failed first upload: deleting it also removes its empty draft contract. */
  ownsDraftContract: boolean
}

interface ApiDocumentRow {
  id: number
  contract_id: number
  contract_title: string
  original_filename: string
  file_size_bytes: number
  page_count: number
  is_scanned: boolean
  status: ApiStatus['status']
  error_message: string | null
  uploaded_at: string
  is_only_document: boolean
}

/** Rough progress per stage for the list (the exact number comes from /status, per document). */
const STAGE_PROGRESS = { uploaded: 0, extracting: 5, chunking: 70, embedding: 85, analyzing: 92 } as const

function toRow(d: ApiDocumentRow): DocumentRow {
  const done = d.status === 'completed'
  const failed = d.status === 'failed'
  return {
    id: d.id,
    originalFilename: d.original_filename,
    fileSizeBytes: d.file_size_bytes,
    pageCount: d.page_count,
    isScanned: d.is_scanned,
    uploadedAt: d.uploaded_at,
    status: done ? 'completed' : failed ? 'failed' : 'processing',
    stage: done ? null : failed ? 'failed' : d.status === 'uploaded' ? 'extracting' : d.status,
    progress: done ? 100 : failed ? 0 : STAGE_PROGRESS[d.status as keyof typeof STAGE_PROGRESS],
    errorMessage: failed ? d.error_message : null,
    contractId: d.contract_id,
    contractTitle: d.contract_title,
    isOnlyDocument: d.is_only_document,
    ownsDraftContract: failed && d.is_only_document,
  }
}

/**
 * Every document (the page filters, sorts and counts them itself, and the summary tiles need all of them).
 * The API sends at most 100 per request, so larger libraries arrive page by page. Fine for a personal contract
 * collection; a very large one would move the filtering to the server, like the Contracts page.
 */
export async function listDocuments(): Promise<DocumentRow[]> {
  type Page = { items: ApiDocumentRow[]; total_pages: number }
  const get = (page: number) => api.get<Page>('/documents', { query: { page, page_size: 100, sort_by: 'uploaded_at', order: 'desc' } })
  const first = await get(1)
  const rest = await Promise.all(Array.from({ length: first.total_pages - 1 }, (_, i) => get(i + 2)))
  return [first, ...rest].flatMap((p) => p.items).map(toRow)
}

/** Thrown when deleting would leave a contract without any source document. */
export class LastDocumentError extends Error {}

export async function deleteDocument(documentId: number): Promise<void> {
  try {
    await api.delete(`/documents/${documentId}`)
  } catch (e) {
    if (e instanceof ApiError && e.code === 'ONLY_DOCUMENT') throw new LastDocumentError(e.message)
    throw e
  }
  emitChange('documents')
}

// ---------- page text and the original file ----------

export interface PageText {
  pageNumber: number
  pageCount: number
  text: string
  ocrUsed: boolean
  /** 0–100 for scanned pages: how sure the OCR was. Below 85 the text may contain misread words or numbers. */
  ocrConfidence: number | null
}

/** Pages read with less OCR confidence than this get a "hard to read — check the original" warning (step 4.7). */
export const OCR_WARNING_BELOW = 85

export async function getPageText(documentId: number, pageNumber: number): Promise<PageText> {
  const p = await api.get<{ page_number: number; page_count: number; text: string; ocr_used: boolean; ocr_confidence: number | null }>(
    `/documents/${documentId}/pages/${pageNumber}`,
  )
  return { pageNumber: p.page_number, pageCount: p.page_count, text: p.text, ocrUsed: p.ocr_used, ocrConfidence: p.ocr_confidence }
}

/**
 * The original PDF. A plain link can't send the access token, so it is fetched with the token, turned into a
 * temporary local URL, and saved (or opened in a new tab to read).
 */
export async function downloadDocument(documentId: number, filename: string, mode: 'save' | 'open' = 'save'): Promise<void> {
  const blob = await (await apiFetch('GET', `/documents/${documentId}/file`)).blob()
  const url = URL.createObjectURL(blob)
  if (mode === 'open') window.open(url, '_blank', 'noopener')
  else {
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
  }
  setTimeout(() => URL.revokeObjectURL(url), 60_000) // give the new tab time to load it
}
