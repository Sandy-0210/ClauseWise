import { FileText } from 'lucide-react'
import { cn } from '@/lib/utils'

/**
 * "p. 4" chip shown next to every AI finding. Clicking opens the document at that page,
 * so the user can check the AI against the original text — the core trust feature of ClauseWise.
 */
export function PageRef({ page, onOpen, className }: { page: number; onOpen: (page: number) => void; className?: string }) {
  return (
    <button
      onClick={() => onOpen(page)}
      title={`Open the document at page ${page}`}
      // No aria-label: the spoken name must CONTAIN the visible text "p. 4" (WCAG 2.5.3 Label in Name),
      // so voice-control users can say "click p. 4". Extra context is added as screen-reader-only text.
      className={cn(
        'inline-flex shrink-0 cursor-pointer items-center gap-1 rounded-md border border-border bg-surface px-1.5 py-0.5 font-mono text-[11px] text-fg-muted transition-colors hover:border-primary hover:text-primary',
        className,
      )}
    >
      <FileText className="size-3" aria-hidden />p. {page}
      <span className="sr-only"> — open the source document at this page</span>
    </button>
  )
}
