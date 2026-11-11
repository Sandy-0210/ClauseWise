import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { Download, ExternalLink, Eye, MoreHorizontal, RotateCw, Trash2 } from 'lucide-react'
import { DropdownMenu, type MenuItem } from '@/components/ui'
import type { DocumentRow } from '@/services/documents'

export interface DocumentActionHandlers {
  onPreview: (row: DocumentRow) => void
  onReprocess: (row: DocumentRow) => void
  onDelete: (row: DocumentRow) => void
}

export function DocumentRowActions({ row, onPreview, onReprocess, onDelete }: { row: DocumentRow } & DocumentActionHandlers) {
  const navigate = useNavigate()
  const items: MenuItem[] = [
    { label: row.status === 'completed' ? 'View extracted text' : 'Text available after processing', icon: <Eye />, onSelect: () => onPreview(row), disabled: row.status !== 'completed' },
    { label: 'Open contract', icon: <ExternalLink />, onSelect: () => navigate(`/contracts/${row.contractId}`) },
    { label: 'Download PDF', icon: <Download />, onSelect: () => toast('Downloading the original PDF needs the backend — coming in Phase 7.', { icon: 'ℹ️' }) },
    ...(row.status === 'failed' ? [{ label: 'Try processing again', icon: <RotateCw />, onSelect: () => onReprocess(row) }] : []),
    'separator',
    {
      label: row.isOnlyDocument ? 'Delete (only file — delete the contract)' : 'Delete document',
      icon: <Trash2 />,
      danger: true,
      disabled: row.isOnlyDocument || row.status === 'processing',
      onSelect: () => onDelete(row),
    },
  ]
  return (
    <DropdownMenu
      width={264}
      items={items}
      trigger={(props) => (
        <button
          {...props}
          aria-label={`Actions for ${row.originalFilename}`}
          className="flex size-8 cursor-pointer items-center justify-center rounded-lg text-fg-subtle hover:bg-surface-muted hover:text-fg aria-expanded:bg-surface-muted aria-expanded:text-fg"
        >
          <MoreHorizontal className="size-4" />
        </button>
      )}
    />
  )
}
