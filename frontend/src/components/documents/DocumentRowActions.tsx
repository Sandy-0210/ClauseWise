import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { Download, ExternalLink, Eye, MoreHorizontal, RotateCw, Trash2 } from 'lucide-react'
import { DropdownMenu, type MenuItem } from '@/components/ui'
import { errorMessage } from '@/hooks/useAsync'
import { downloadDocument, type DocumentRow } from '@/services/documents'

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
    { label: 'Download PDF', icon: <Download />, onSelect: () => downloadDocument(row.id, row.originalFilename).catch((e) => toast.error(errorMessage(e))) },
    ...(row.status === 'failed' ? [{ label: 'Try processing again', icon: <RotateCw />, onSelect: () => onReprocess(row) }] : []),
    'separator',
    {
      label: row.isOnlyDocument && !row.ownsDraftContract ? 'Delete (only file — delete the contract)' : 'Delete document',
      icon: <Trash2 />,
      danger: true,
      // The API refuses to delete a contract's only file — except a failed first upload, which takes its empty draft with it.
      disabled: (row.isOnlyDocument && !row.ownsDraftContract) || row.status === 'processing',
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
