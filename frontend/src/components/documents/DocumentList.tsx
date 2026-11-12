import { Link } from 'react-router-dom'
import { AlertTriangle, FileText, Loader2, ScanLine } from 'lucide-react'
import { Badge } from '@/components/ui'
import { formatDate } from '@/lib/format'
import { formatBytes } from '@/lib/pdf'
import { cn } from '@/lib/utils'
import type { DocumentRow } from '@/services/documents'
import { DocumentRowActions, type DocumentActionHandlers } from './DocumentRowActions'

const stageLabels: Record<string, string> = {
  extracting: 'Reading text',
  chunking: 'Splitting',
  embedding: 'Indexing',
  analyzing: 'AI analysis',
}

/** Status cell: a badge, plus the live stage and a thin progress bar while processing. */
function StatusCell({ row }: { row: DocumentRow }) {
  if (row.status === 'completed') return <Badge variant="success" dot>Processed</Badge>
  if (row.status === 'failed')
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-danger-soft-fg" title={row.errorMessage ?? undefined}>
        <AlertTriangle className="size-3.5" aria-hidden /> Failed
      </span>
    )
  return (
    <div className="w-32">
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-primary">
        <Loader2 className="size-3.5 animate-spin" aria-hidden /> {stageLabels[row.stage ?? ''] ?? 'Processing'}
      </span>
      <div className="mt-1 h-1 rounded-full bg-surface-muted" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={row.progress} aria-label={`Processing ${row.originalFilename}`}>
        <div className="h-1 rounded-full bg-primary transition-[width] duration-700" style={{ width: `${Math.max(4, row.progress)}%` }} />
      </div>
    </div>
  )
}

/** `wide`: phone cards have room for the full name; the table column must stay narrow. */
function FileCell({ row, wide = false }: { row: DocumentRow; wide?: boolean }) {
  return (
    <div className="flex min-w-0 items-center gap-3">
      <span className={cn('flex size-9 shrink-0 items-center justify-center rounded-lg', row.status === 'failed' ? 'bg-danger-soft text-danger-soft-fg' : 'bg-surface-muted text-fg-muted')}>
        <FileText className="size-4" aria-hidden />
      </span>
      <div className="min-w-0">
        <p className={cn('truncate font-medium text-fg', wide ? 'max-w-full' : 'max-w-40 xl:max-w-72')} title={row.originalFilename}>
          {row.originalFilename}
        </p>
        <div className="flex items-center gap-1.5 text-xs text-fg-muted">
          {/* Upload date lives here on medium screens, where the table has no Uploaded column. */}
          <span className="xl:hidden">{formatDate(row.uploadedAt)}</span>
          {row.isScanned && (
            <span className="inline-flex items-center gap-0.5 text-info-soft-fg" title="Scanned — text read with OCR">
              <ScanLine className="size-3" aria-hidden /> OCR
            </span>
          )}
          {row.status === 'failed' && row.errorMessage && <span className="max-w-40 truncate text-danger-soft-fg xl:max-w-72">{row.errorMessage}</span>}
        </div>
      </div>
    </div>
  )
}

interface Props extends DocumentActionHandlers {
  rows: DocumentRow[]
}

export function DocumentTable({ rows, ...actions }: Props) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[660px] text-sm">
        <thead>
          <tr className="border-b border-border bg-surface-muted/60 text-left text-xs whitespace-nowrap text-fg-subtle">
            <th scope="col" className="py-2.5 pl-5 font-medium">File</th>
            <th scope="col" className="px-2 py-2.5 font-medium xl:px-3">Contract</th>
            <th scope="col" className="px-2 py-2.5 text-right font-medium xl:px-3">Pages</th>
            <th scope="col" className="px-2 py-2.5 text-right font-medium xl:px-3">Size</th>
            <th scope="col" className="hidden px-2 py-2.5 font-medium xl:table-cell xl:px-3">Uploaded</th>
            <th scope="col" className="px-2 py-2.5 font-medium xl:px-3">Status</th>
            <th scope="col" className="w-12" aria-label="Actions" />
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((r) => (
            <tr key={r.id} className="hover:bg-surface-muted/50">
              <td className="py-3 pl-5">
                <FileCell row={r} />
              </td>
              <td className="px-2 py-3 xl:px-3">
                <Link to={`/contracts/${r.contractId}?tab=documents`} className="block max-w-36 truncate text-fg-muted hover:text-primary hover:underline xl:max-w-64" title={r.contractTitle}>
                  {r.contractTitle}
                </Link>
                {r.contractArchived && <span className="text-xs text-fg-subtle">Archived</span>}
              </td>
              <td className="px-2 py-3 text-right tabular-nums xl:px-3">{r.pageCount || '—'}</td>
              <td className="px-2 py-3 text-right whitespace-nowrap tabular-nums xl:px-3">{formatBytes(r.fileSizeBytes)}</td>
              <td className="hidden px-2 py-3 whitespace-nowrap text-fg-muted xl:table-cell xl:px-3">{formatDate(r.uploadedAt)}</td>
              <td className="px-2 py-3 xl:px-3">
                <StatusCell row={r} />
              </td>
              <td className="pr-4">
                <DocumentRowActions row={r} {...actions} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** Phone layout. */
export function DocumentCards({ rows, ...actions }: Props) {
  return (
    <ul className="divide-y divide-border">
      {rows.map((r) => (
        <li key={r.id} className="flex gap-3 px-4 py-4">
          <div className="min-w-0 flex-1 space-y-2">
            <FileCell row={r} wide />
            <Link to={`/contracts/${r.contractId}?tab=documents`} className="block truncate text-xs text-fg-muted hover:text-primary">
              {r.contractTitle}
            </Link>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-fg-muted">
              <StatusCell row={r} />
              <span>{r.pageCount ? `${r.pageCount} pages` : '—'}</span>
              <span>{formatBytes(r.fileSizeBytes)}</span>
            </div>
          </div>
          <DocumentRowActions row={r} {...actions} />
        </li>
      ))}
    </ul>
  )
}
