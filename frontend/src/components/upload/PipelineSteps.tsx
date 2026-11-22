import { Check, Loader2, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { ProcessingStatus } from '@/services/documents'

const PIPELINE = [
  { stage: 'extracting', label: 'Reading text', scannedLabel: 'Reading text (OCR)' },
  { stage: 'chunking', label: 'Splitting into passages' },
  { stage: 'embedding', label: 'Indexing for search' },
  { stage: 'analyzing', label: 'AI analysis' },
] as const

/** Compact horizontal progress through the 4 server stages for one file. */
export function PipelineSteps({ status, scanned }: { status: ProcessingStatus; scanned: boolean }) {
  const failed = status.stage === 'failed'
  const done = status.stage === 'completed'
  // When failed, the API says which step it stopped at.
  const currentIndex = done ? PIPELINE.length : failed ? Math.max(0, PIPELINE.findIndex((p) => p.stage === status.failedAt)) : PIPELINE.findIndex((p) => p.stage === status.stage)

  return (
    <div>
      <div className="h-1.5 overflow-hidden rounded-full bg-surface-muted" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={status.progress} aria-label="Processing progress">
        <div className={cn('h-full rounded-full transition-[width] duration-700', failed ? 'bg-danger' : done ? 'bg-success' : 'bg-primary')} style={{ width: `${failed ? 100 : Math.max(4, status.progress)}%` }} />
      </div>
      <ol className="mt-2.5 grid grid-cols-2 gap-x-3 gap-y-1.5 sm:grid-cols-4">
        {PIPELINE.map((p, i) => {
          const state = i < currentIndex ? 'done' : i === currentIndex ? (failed ? 'failed' : 'active') : 'todo'
          return (
            <li key={p.stage} className={cn('flex items-center gap-1.5 text-xs', state === 'todo' ? 'text-fg-subtle' : state === 'failed' ? 'text-danger-soft-fg' : 'text-fg')}>
              {state === 'done' && <Check className="size-3.5 text-success" aria-hidden />}
              {state === 'active' && <Loader2 className="size-3.5 animate-spin text-primary" aria-hidden />}
              {state === 'failed' && <X className="size-3.5" aria-hidden />}
              {state === 'todo' && <span className="size-1.5 rounded-full bg-border-strong" aria-hidden />}
              {p.stage === 'extracting' && scanned ? PIPELINE[0].scannedLabel : p.label}
              <span className="sr-only"> — {state === 'todo' ? 'waiting' : state}</span>
            </li>
          )
        })}
      </ol>
    </div>
  )
}
