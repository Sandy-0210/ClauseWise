import { AlertTriangle, FileStack, HardDrive, Layers } from 'lucide-react'
import { formatBytes } from '@/lib/pdf'
import { cn } from '@/lib/utils'
import type { DocumentRow } from '@/services/documents'

/** Plan storage limit shown in the meter (a product decision; enforced by the backend later). */
const STORAGE_QUOTA_BYTES = 1024 ** 3 // 1 GB

function Tile({ label, value, detail, icon, children }: { label: string; value: string; detail?: string; icon: React.ReactNode; children?: React.ReactNode }) {
  return (
    <div className="rounded-2xl border border-border bg-surface p-4 shadow-card">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm text-fg-muted">{label}</span>
        <span className="text-fg-subtle [&>svg]:size-4">{icon}</span>
      </div>
      <p className="mt-2 text-2xl font-semibold tracking-tight">{value}</p>
      {detail && <p className="mt-0.5 text-xs text-fg-muted">{detail}</p>}
      {children}
    </div>
  )
}

export function DocumentStats({ rows }: { rows: DocumentRow[] }) {
  const pages = rows.reduce((s, r) => s + r.pageCount, 0)
  const bytes = rows.reduce((s, r) => s + r.fileSizeBytes, 0)
  const scanned = rows.filter((r) => r.isScanned).length
  const failed = rows.filter((r) => r.status === 'failed').length
  const processing = rows.filter((r) => r.status === 'processing').length
  const used = bytes / STORAGE_QUOTA_BYTES

  return (
    <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
      <Tile label="Documents" value={String(rows.length)} detail={`${new Set(rows.map((r) => r.contractId)).size} contracts`} icon={<FileStack />} />
      <Tile label="Pages read" value={pages.toLocaleString('en-IN')} detail={`${scanned} scanned (OCR)`} icon={<Layers />} />
      <Tile label="Storage" value={formatBytes(bytes)} icon={<HardDrive />}>
        {/* Meter: how much of the 1 GB plan is used. The text carries the number; the bar is a visual aid. */}
        <div className="mt-2 h-1.5 rounded-full bg-surface-muted" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(used * 100)} aria-label="Storage used">
          <div className={cn('h-1.5 rounded-full', used > 0.9 ? 'bg-danger' : used > 0.75 ? 'bg-warning' : 'bg-primary')} style={{ width: `${Math.max(1, used * 100)}%` }} />
        </div>
        <p className="mt-1 text-xs text-fg-muted">of 1 GB</p>
      </Tile>
      <Tile
        label="Needs attention"
        value={String(failed + processing)}
        detail={failed ? `${failed} failed · ${processing} processing` : processing ? `${processing} processing` : 'All files processed'}
        icon={<AlertTriangle className={failed ? 'text-danger-soft-fg' : undefined} />}
      />
    </div>
  )
}
