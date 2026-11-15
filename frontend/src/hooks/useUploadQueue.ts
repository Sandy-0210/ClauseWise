import { useCallback, useEffect, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { errorMessage } from './useAsync'
import { inspectPdf, MAX_FILE_BYTES, titleFromFilename, type PdfInspection } from '@/lib/pdf'
import { DuplicateFileError, getProcessingStatus, reprocessDocument, uploadDocument, type ProcessingStatus } from '@/services/documents'
import type { ContractType } from '@/types'

/**
 * Each file in the queue moves through a small "state machine":
 *
 *   checking ──► invalid                      (not a PDF, too big, encrypted, duplicate in list or already uploaded)
 *       └──────► ready ──► uploading ──► processing ──► completed
 *                  ▲           │                   └──► failed ──(retry)──► processing
 *                  └─(cancel)──┘
 *
 * Keeping the allowed transitions explicit makes the UI simple: every status has exactly one look.
 */
export type ItemStatus = 'checking' | 'invalid' | 'ready' | 'uploading' | 'processing' | 'completed' | 'failed'

export interface UploadMetaForm {
  title: string
  contractType: ContractType
  counterparty: string
  existingContractId: number | null
}

export interface UploadItem {
  id: string
  file: File
  status: ItemStatus
  error: string | null
  /** Non-blocking notice, e.g. "you uploaded this file before". */
  warning: { message: string; contractId: number } | null
  inspection: PdfInspection | null
  meta: UploadMetaForm
  uploadProgress: number
  processing: ProcessingStatus | null
}

export const MAX_FILES = 10
const POLL_MS = 1000

/** A first guess at the contract type from the file name. The AI confirms it later. */
function guessType(name: string): ContractType {
  const n = name.toLowerCase()
  if (/lease|rent|tenan/.test(n)) return 'rental'
  if (/\bnda\b|non.?disclosure|confidential/.test(n)) return 'nda'
  if (/employ|offer|appointment/.test(n)) return 'employment'
  if (/freelanc|consult/.test(n)) return 'freelance'
  if (/loan|credit|emi/.test(n)) return 'loan'
  if (/partner/.test(n)) return 'partnership'
  if (/service|msa|sow|vendor|licen[cs]e|saas/.test(n)) return 'service'
  return 'other'
}

let counter = 0

export function useUploadQueue(defaultContractId: number | null) {
  const [items, setItems] = useState<UploadItem[]>([])
  // AbortControllers aren't UI data, so they live in a ref (changing them doesn't re-render).
  const controllers = useRef(new Map<string, AbortController>())
  // A ref copy of items lets async callbacks read the latest list without stale closures.
  const itemsRef = useRef(items)
  useEffect(() => {
    itemsRef.current = items
  }, [items])

  const update = useCallback((id: string, patch: Partial<UploadItem> | ((item: UploadItem) => Partial<UploadItem>)) => {
    setItems((list) => list.map((it) => (it.id === id ? { ...it, ...(typeof patch === 'function' ? patch(it) : patch) } : it)))
  }, [])

  const addFiles = useCallback(
    (files: File[]) => {
      const room = MAX_FILES - itemsRef.current.length
      if (files.length > room) toast.error(`You can add up to ${MAX_FILES} files at a time.`)
      const accepted = files.slice(0, Math.max(0, room))
      const newItems: UploadItem[] = accepted.map((file) => ({
        id: `f${++counter}`,
        file,
        status: 'checking',
        error: null,
        warning: null,
        inspection: null,
        meta: { title: titleFromFilename(file.name), contractType: guessType(file.name), counterparty: '', existingContractId: defaultContractId },
        uploadProgress: 0,
        processing: null,
      }))
      setItems((list) => [...list, ...newItems])

      // Check every file (in parallel). Cheap checks first, so a 2 GB file is rejected without reading it.
      for (const item of newItems) {
        const fail = (error: string) => update(item.id, { status: 'invalid', error })
        if (item.file.size === 0) {
          fail('This file is empty.')
          continue
        }
        if (item.file.size > MAX_FILE_BYTES) {
          fail('Larger than the 20 MB limit. Try compressing the PDF or splitting it.')
          continue
        }
        inspectPdf(item.file)
          .then((inspection) => {
            if (!inspection.isPdf) return fail("This isn't a PDF. We checked the file's contents, not just its name.")
            if (inspection.encrypted) return fail('This PDF is password-protected. Remove the password (e.g. “Print → Save as PDF”) and add it again.')
            // Duplicate check happens INSIDE the state update: React hands us the latest list there.
            // (Reading a copy of the list from outside caused a race — two identical files checked
            // at the same moment both looked unique.)
            setItems((list) => {
              const twin = list.find((o) => o.id !== item.id && o.inspection?.sha256 === inspection.sha256 && o.status !== 'invalid')
              return list.map((it) =>
                it.id !== item.id
                  ? it
                  : twin
                    ? { ...it, status: 'invalid', inspection, error: `Same file as “${twin.file.name}” already in the list.` }
                    : { ...it, status: 'ready', inspection },
              )
            })
          })
          .catch(() => fail("Couldn't read this file."))
      }
    },
    [defaultContractId, update],
  )

  const start = useCallback(
    async (id: string) => {
      const item = itemsRef.current.find((i) => i.id === id)
      if (!item || item.status !== 'ready' || !item.inspection) return
      if (!item.meta.title.trim()) {
        update(id, { error: 'Add a title before uploading.' })
        return
      }
      const controller = new AbortController()
      controllers.current.set(id, controller)
      update(id, { status: 'uploading', uploadProgress: 0, error: null })
      try {
        const { documentId, contractId } = await uploadDocument(
          item.file,
          { ...item.meta, title: item.meta.title.trim() },
          (pct) => update(id, { uploadProgress: pct }),
          controller.signal,
        )
        update(id, { status: 'processing', processing: { documentId, contractId, stage: 'extracting', progress: 0, errorMessage: null } })
      } catch (e) {
        if (e instanceof DOMException && e.name === 'AbortError') {
          update(id, { status: 'ready', uploadProgress: 0 })
          toast(`Upload of “${item.file.name}” cancelled`)
        } else if (e instanceof DuplicateFileError) {
          // The API compares fingerprints (SHA-256) with everything you uploaded before and refuses an exact copy.
          update(id, { status: 'invalid', uploadProgress: 0, warning: { message: e.message, contractId: e.contractId } })
        } else {
          // Not a PDF, too large, contract not found… the API's own message says what to do.
          update(id, { status: 'ready', uploadProgress: 0, error: errorMessage(e, 'Upload failed. Check your connection and try again.') })
        }
      } finally {
        controllers.current.delete(id)
      }
    },
    [update],
  )

  const uploadAll = useCallback(() => {
    for (const it of itemsRef.current) if (it.status === 'ready') void start(it.id)
  }, [start])

  const cancel = useCallback((id: string) => controllers.current.get(id)?.abort(), [])

  const remove = useCallback((id: string) => {
    controllers.current.get(id)?.abort()
    setItems((list) => list.filter((i) => i.id !== id))
  }, [])

  const retry = useCallback(
    async (id: string) => {
      const item = itemsRef.current.find((i) => i.id === id)
      if (!item?.processing) return
      try {
        await reprocessDocument(item.processing.documentId)
      } catch (e) {
        toast.error(errorMessage(e))
        return
      }
      update(id, (it) => ({ status: 'processing', error: null, processing: it.processing && { ...it.processing, stage: 'extracting', progress: 0, errorMessage: null } }))
    },
    [update],
  )

  const updateMeta = useCallback((id: string, patch: Partial<UploadMetaForm>) => update(id, (it) => ({ meta: { ...it.meta, ...patch }, error: it.status === 'ready' ? null : it.error })), [update])

  const clearFinished = useCallback(() => setItems((list) => list.filter((i) => i.status !== 'completed' && i.status !== 'invalid')), [])

  // Poll the "server" for every item that is processing (like GET /documents/{id}/status).
  const processingIds = items.filter((i) => i.status === 'processing').map((i) => i.id).join(',')
  useEffect(() => {
    if (!processingIds) return
    const timer = setInterval(async () => {
      for (const item of itemsRef.current) {
        if (item.status !== 'processing' || !item.processing) continue
        let status
        try {
          status = await getProcessingStatus(item.processing.documentId)
        } catch {
          continue // a missed status check isn't a failed upload — just ask again on the next tick
        }
        if (status.stage === 'completed') {
          update(item.id, { status: 'completed', processing: status })
          toast.success(`“${item.meta.title}” is analysed`)
        } else if (status.stage === 'failed') {
          update(item.id, { status: 'failed', processing: status, error: status.errorMessage })
        } else {
          update(item.id, { processing: status })
        }
      }
    }, POLL_MS)
    return () => clearInterval(timer) // stop polling when nothing is processing or the page closes
  }, [processingIds, update])

  return { items, addFiles, updateMeta, start, uploadAll, cancel, remove, retry, clearFinished }
}
