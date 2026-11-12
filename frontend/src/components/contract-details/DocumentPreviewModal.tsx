import { ChevronLeft, ChevronRight, ScanLine } from 'lucide-react'
import { Badge, Button, Modal } from '@/components/ui'
import type { ContractDocument } from '@/types'

interface Props {
  document: ContractDocument | null
  page: number
  onPageChange: (page: number) => void
  onClose: () => void
}

/**
 * Shows the text extracted from each PDF page (the `document_pages` table).
 * In Phase 7 we can add a real PDF viewer; the extracted text is what the AI actually read,
 * so it's the right thing to check AI answers against.
 */
export function DocumentPreviewModal({ document: doc, page, onPageChange, onClose }: Props) {
  const current = doc?.pages.find((p) => p.pageNumber === page)
  const count = doc?.pageCount ?? 0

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
      {doc?.isScanned && (
        <Badge variant="info" className="mb-3">
          <ScanLine className="size-3" aria-hidden /> Scanned document — text read with OCR, small errors possible
        </Badge>
      )}
      <div className="max-h-[55vh] overflow-y-auto rounded-lg border border-border bg-surface-muted p-5">
        <p className="mb-3 font-mono text-[11px] tracking-wider text-fg-subtle uppercase">Page {page}</p>
        <pre className="font-sans text-sm leading-relaxed whitespace-pre-wrap text-fg">{current?.text ?? 'No text on this page.'}</pre>
      </div>
    </Modal>
  )
}
