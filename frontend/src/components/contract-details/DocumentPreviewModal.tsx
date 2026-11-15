import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { AlertTriangle, ChevronLeft, ChevronRight, ExternalLink, ScanLine } from 'lucide-react'
import { Badge, Button, Modal, Skeleton } from '@/components/ui'
import { errorMessage } from '@/hooks/useAsync'
import { downloadDocument, getPageText, OCR_WARNING_BELOW, type PageText } from '@/services/documents'
import type { ContractDocument } from '@/types'

interface Props {
  document: ContractDocument | null
  page: number
  onPageChange: (page: number) => void
  onClose: () => void
}

/**
 * Shows the text extracted from each PDF page (the `document_pages` table) — exactly what the AI read, so it's the
 * right thing to check AI answers against. Step 7.4: pages are loaded from the API one at a time
 * (`GET /documents/{id}/pages/{n}`) unless the caller already has them. A scanned page the OCR found hard to read
 * (confidence below 85) says so and offers the original PDF.
 */
export function DocumentPreviewModal({ document: doc, page, onPageChange, onClose }: Props) {
  const given = doc?.pages.find((p) => p.pageNumber === page)
  const [loaded, setLoaded] = useState<{ key: string; page: PageText | null; error: string | null } | null>(null)
  const key = doc ? `${doc.id}:${page}` : ''
  const needsFetch = doc !== null && !given

  useEffect(() => {
    if (!needsFetch || !doc) return
    let ignore = false
    getPageText(doc.id, page)
      .then((p) => !ignore && setLoaded({ key, page: p, error: null }))
      .catch((e) => !ignore && setLoaded({ key, page: null, error: errorMessage(e, "Couldn't load this page.") }))
    return () => {
      ignore = true
    }
  }, [needsFetch, doc, page, key])

  const fetched = loaded?.key === key ? loaded : null
  const text = given?.text ?? fetched?.page?.text
  const count = fetched?.page?.pageCount ?? doc?.pageCount ?? 0
  const confidence = fetched?.page?.ocrConfidence ?? null
  const hardToRead = confidence !== null && confidence < OCR_WARNING_BELOW

  const openOriginal = async () => {
    if (!doc) return
    try {
      await downloadDocument(doc.id, doc.originalFilename, 'open')
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  return (
    <Modal
      open={doc !== null}
      onClose={onClose}
      size="lg"
      title={doc?.originalFilename ?? ''}
      description="Text extracted from the PDF — this is exactly what the AI read."
      footer={
        <div className="flex w-full items-center justify-between gap-2">
          <Button variant="outline" size="sm" leftIcon={<ChevronLeft className="size-4" />} disabled={page <= 1} onClick={() => onPageChange(page - 1)}>
            Previous
          </Button>
          <span className="text-sm text-fg-muted tabular-nums" aria-live="polite">
            Page {page} of {count}
          </span>
          <Button variant="outline" size="sm" rightIcon={<ChevronRight className="size-4" />} disabled={page >= count} onClick={() => onPageChange(page + 1)}>
            Next
          </Button>
        </div>
      }
    >
      {hardToRead ? (
        <div role="alert" className="mb-3 flex flex-wrap items-start gap-x-3 gap-y-2 rounded-lg bg-warning-soft px-3 py-2.5 text-sm text-warning-soft-fg">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span className="flex-1">
            Hard to read: this scanned page was read with {Math.round(confidence)}% confidence, so words or numbers may be wrong.
            Check the original before relying on it.
          </span>
          <Button size="sm" variant="outline" rightIcon={<ExternalLink className="size-3.5" />} onClick={openOriginal}>
            Open the original PDF
          </Button>
        </div>
      ) : (
        (doc?.isScanned || fetched?.page?.ocrUsed) && (
          <Badge variant="info" className="mb-3">
            <ScanLine className="size-3" aria-hidden /> Scanned page — text read with OCR{confidence !== null ? ` (${Math.round(confidence)}% confidence)` : ''}
          </Badge>
        )
      )}
      <div className="max-h-[55vh] overflow-y-auto rounded-lg border border-border bg-surface-muted p-5">
        <p className="mb-3 font-mono text-[11px] tracking-wider text-fg-subtle uppercase">Page {page}</p>
        {needsFetch && !fetched ? (
          <div className="space-y-2" aria-busy="true" aria-label="Loading page text">
            <Skeleton className="h-4" />
            <Skeleton className="h-4 w-5/6" />
            <Skeleton className="h-4 w-2/3" />
          </div>
        ) : fetched?.error ? (
          <p role="alert" className="text-sm text-danger-soft-fg">{fetched.error}</p>
        ) : (
          <pre className="font-sans text-sm leading-relaxed whitespace-pre-wrap text-fg">{text || 'No text on this page.'}</pre>
        )}
      </div>
    </Modal>
  )
}
