import { Link } from 'react-router-dom'
import { AlertTriangle, ArrowRight, CheckCircle2, FileText, FileWarning, Loader2, RotateCw, ScanLine, X } from 'lucide-react'
import { Badge, Button, Card, Input, Select } from '@/components/ui'
import type { UploadItem, UploadMetaForm } from '@/hooks/useUploadQueue'
import { contractTypeLabels } from '@/lib/format'
import { formatBytes } from '@/lib/pdf'
import { cn } from '@/lib/utils'
import { PipelineSteps } from './PipelineSteps'

interface Props {
  item: UploadItem
  contracts: { id: number; title: string }[]
  onMeta: (patch: Partial<UploadMetaForm>) => void
  onUpload: () => void
  onCancel: () => void
  onRemove: () => void
  onRetry: () => void
}

const typeOptions = Object.entries(contractTypeLabels).map(([value, label]) => ({ value, label }))

/** One file in the queue. Its look is decided entirely by `item.status` (see useUploadQueue). */
export function UploadItemCard({ item, contracts, onMeta, onUpload, onCancel, onRemove, onRetry }: Props) {
  const { status, inspection, meta } = item
  const editable = status === 'ready'
  const busy = status === 'uploading' || status === 'processing'

  const icon =
    status === 'invalid' || status === 'failed' ? (
      <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-danger-soft text-danger-soft-fg"><FileWarning className="size-5" aria-hidden /></span>
    ) : status === 'completed' ? (
      <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-success-soft text-success-soft-fg"><CheckCircle2 className="size-5" aria-hidden /></span>
    ) : (
      <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary-soft text-primary-soft-fg"><FileText className="size-5" aria-hidden /></span>
    )

  const contractOptions = [{ value: 'new', label: 'A new contract' }, ...contracts.map((c) => ({ value: String(c.id), label: `New version of: ${c.title}` }))]

  return (
    <Card className={cn('p-4 sm:p-5', status === 'invalid' && 'border-danger/30')}>
      {/* Top row: file info + status + actions */}
      <div className="flex items-start gap-3">
        {icon}
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium text-fg" title={item.file.name}>{item.file.name}</p>
          <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-fg-muted">
            <span>{formatBytes(item.file.size)}</span>
            {inspection && inspection.pageCount > 0 && <span>· {inspection.pageCount} page{inspection.pageCount > 1 ? 's' : ''}</span>}
            {status === 'checking' && (
              <span className="flex items-center gap-1"><Loader2 className="size-3 animate-spin" aria-hidden /> Checking file…</span>
            )}
            {inspection?.likelyScanned && status !== 'invalid' && (
              <Badge variant="info" title="No text layer found — pages are probably images. We'll use OCR to read them.">
                <ScanLine className="size-3" aria-hidden /> Scanned · OCR
              </Badge>
            )}
            {status === 'ready' && <Badge variant="success" dot>Ready</Badge>}
            {status === 'completed' && <Badge variant="success" dot>Analysed</Badge>}
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {status === 'uploading' && <Button size="sm" variant="ghost" onClick={onCancel}>Cancel</Button>}
          {!busy && (
            <button onClick={onRemove} aria-label={`Remove ${item.file.name}`} className="flex size-8 cursor-pointer items-center justify-center rounded-lg text-fg-subtle hover:bg-surface-muted hover:text-fg">
              <X className="size-4" />
            </button>
          )}
        </div>
      </div>

      {/* Error / warning messages */}
      {item.error && (
        <p role="alert" className="mt-3 flex gap-2 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger-soft-fg">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden /> {item.error}
        </p>
      )}
      {/* The API refuses an exact copy of a file you already uploaded (same SHA-256): point to where it is. */}
      {item.warning && (status === 'ready' || status === 'invalid') && (
        <p role="alert" className="mt-3 flex flex-wrap gap-x-2 gap-y-1 rounded-lg bg-warning-soft px-3 py-2 text-sm text-warning-soft-fg">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden /> {item.warning.message}
          <Link to={`/contracts/${item.warning.contractId}`} className="font-medium underline">Open that contract</Link>
        </p>
      )}

      {/* Details form — only while the file is ready to go */}
      {editable && (
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <Select
              label="Add to"
              value={meta.existingContractId === null ? 'new' : String(meta.existingContractId)}
              onChange={(e) => onMeta({ existingContractId: e.target.value === 'new' ? null : Number(e.target.value) })}
              options={contractOptions}
            />
          </div>
          {meta.existingContractId === null && (
            <>
              <div className="sm:col-span-2">
                <Input label="Contract title" value={meta.title} onChange={(e) => onMeta({ title: e.target.value })} maxLength={255} />
              </div>
              <Select label="Type" hint="Our guess from the file name — the AI double-checks it." value={meta.contractType} onChange={(e) => onMeta({ contractType: e.target.value as UploadMetaForm['contractType'] })} options={typeOptions} />
              <Input label="Other party (optional)" placeholder="e.g. Prestige Estates" value={meta.counterparty} onChange={(e) => onMeta({ counterparty: e.target.value })} hint="Leave empty and the AI will find it." />
            </>
          )}
          <div className="flex justify-end sm:col-span-2">
            <Button onClick={onUpload}>Upload this file</Button>
          </div>
        </div>
      )}

      {/* Upload progress (bytes going to the server) */}
      {status === 'uploading' && (
        <div className="mt-4">
          <div className="mb-1.5 flex justify-between text-xs text-fg-muted">
            <span>Uploading…</span>
            <span className="tabular-nums">{item.uploadProgress}%</span>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-surface-muted" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={item.uploadProgress} aria-label="Upload progress">
            <div className="h-full rounded-full bg-primary transition-[width] duration-100" style={{ width: `${item.uploadProgress}%` }} />
          </div>
        </div>
      )}

      {/* Server-side processing stages */}
      {(status === 'processing' || status === 'completed' || status === 'failed') && item.processing && (
        <div className="mt-4">
          <PipelineSteps status={item.processing} scanned={!!inspection?.likelyScanned} />
          <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
            {status === 'processing' && (
              <span className="mr-auto text-xs text-fg-muted">The AI analysis takes about a minute. You can leave this page — processing continues.</span>
            )}
            {status === 'completed' && item.processing.note && (
              <span role="status" className="mr-auto flex gap-1.5 text-xs text-warning-soft-fg">
                <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden /> {item.processing.note}
              </span>
            )}
            {status === 'failed' && (
              <Button size="sm" variant="outline" leftIcon={<RotateCw className="size-3.5" />} onClick={onRetry}>
                Try again
              </Button>
            )}
            {(status === 'completed' || status === 'processing') && (
              <Link to={`/contracts/${item.processing.contractId}`}>
                <Button size="sm" variant={status === 'completed' ? 'primary' : 'outline'} rightIcon={<ArrowRight className="size-3.5" />}>
                  {status === 'completed' ? 'View analysis' : 'Open contract'}
                </Button>
              </Link>
            )}
          </div>
        </div>
      )}
    </Card>
  )
}
