import { useNavigate } from 'react-router-dom'
import { Archive, ArchiveRestore, Bot, Eye, MoreHorizontal, Star, StarOff, Trash2 } from 'lucide-react'
import { DropdownMenu, type MenuItem } from '@/components/ui'
import type { Contract } from '@/types'

export interface RowActionHandlers {
  onToggleFavorite: (c: Contract) => void
  onArchive: (c: Contract) => void
  onRestore: (c: Contract) => void
  onDelete: (c: Contract) => void
}

/** The "⋯" menu on each contract row. */
export function ContractRowActions({ contract, ...h }: { contract: Contract } & RowActionHandlers) {
  const navigate = useNavigate()
  const archived = contract.status === 'archived'

  const items: MenuItem[] = [
    { label: 'View details', icon: <Eye />, onSelect: () => navigate(`/contracts/${contract.id}`) },
    { label: 'Ask AI about this', icon: <Bot />, onSelect: () => navigate(`/assistant?contract=${contract.id}`), disabled: contract.status === 'processing' },
    {
      label: contract.isFavorite ? 'Remove from favourites' : 'Add to favourites',
      icon: contract.isFavorite ? <StarOff /> : <Star />,
      onSelect: () => h.onToggleFavorite(contract),
    },
    'separator',
    archived
      ? { label: 'Restore', icon: <ArchiveRestore />, onSelect: () => h.onRestore(contract) }
      : { label: 'Archive', icon: <Archive />, onSelect: () => h.onArchive(contract) },
    { label: 'Delete', icon: <Trash2 />, danger: true, onSelect: () => h.onDelete(contract) },
  ]

  return (
    <DropdownMenu
      items={items}
      trigger={(props) => (
        <button
          {...props}
          onClick={(e) => {
            e.stopPropagation() // don't also trigger the row's "open contract" click
            props.onClick()
          }}
          aria-label={`Actions for ${contract.title}`}
          className="flex size-8 cursor-pointer items-center justify-center rounded-lg text-fg-subtle hover:bg-surface-muted hover:text-fg aria-expanded:bg-surface-muted aria-expanded:text-fg"
        >
          <MoreHorizontal className="size-4" />
        </button>
      )}
    />
  )
}
