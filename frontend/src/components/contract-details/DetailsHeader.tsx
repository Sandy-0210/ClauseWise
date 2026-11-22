import { Link } from 'react-router-dom'
import { Archive, ArchiveRestore, BellPlus, Bot, ChevronRight, FileBarChart, MoreHorizontal, Pencil, Star, Trash2 } from 'lucide-react'
import { Badge, Button, DropdownMenu, RiskBadge, type MenuItem } from '@/components/ui'
import { ContractStatusBadge } from '@/components/contracts/ContractStatusBadge'
import { contractTypeLabels, formatCompactINR, formatDate } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { Contract } from '@/types'

interface Props {
  contract: Contract
  onToggleFavorite: () => void
  onEdit: () => void
  onAddReminder: () => void
  onArchive: () => void
  onRestore: () => void
  onDelete: () => void
}

export function DetailsHeader({ contract: c, onToggleFavorite, onEdit, onAddReminder, onArchive, onRestore, onDelete }: Props) {
  const processing = c.status === 'processing' || c.status === 'draft' // no AI results to ask about or report on
  const menu: MenuItem[] = [
    { label: 'Edit details', icon: <Pencil />, onSelect: onEdit, disabled: processing },
    { label: 'Add reminder', icon: <BellPlus />, onSelect: onAddReminder },
    'separator',
    c.status === 'archived'
      ? { label: 'Restore', icon: <ArchiveRestore />, onSelect: onRestore }
      : { label: 'Archive', icon: <Archive />, onSelect: onArchive },
    { label: 'Delete contract', icon: <Trash2 />, onSelect: onDelete, danger: true },
  ]

  return (
    <div className="mb-6">
      {/* Breadcrumb: where you are, and one click back to the list. */}
      <nav aria-label="Breadcrumb" className="mb-3 flex items-center gap-1 text-sm text-fg-muted">
        <Link to="/contracts" className="shrink-0 whitespace-nowrap hover:text-fg hover:underline">
          All Contracts
        </Link>
        <ChevronRight className="size-3.5" aria-hidden />
        <span className="truncate text-fg" aria-current="page">
          {c.title}
        </span>
      </nav>

      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <div className="flex items-start gap-2">
            <h1 className="text-2xl font-semibold tracking-tight">{c.title}</h1>
            <button
              onClick={onToggleFavorite}
              aria-pressed={c.isFavorite}
              aria-label={c.isFavorite ? 'Remove from favourites' : 'Add to favourites'}
              className="mt-1 shrink-0 cursor-pointer rounded-md p-1 hover:bg-surface-muted"
            >
              <Star className={cn('size-5', c.isFavorite ? 'fill-warning text-warning' : 'text-fg-subtle')} />
            </button>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <ContractStatusBadge status={c.status} />
            <Badge>{contractTypeLabels[c.contractType]}</Badge>
            {c.riskLevel && <RiskBadge level={c.riskLevel} />}
          </div>
          <p className="mt-2 text-sm text-fg-muted">
            {[
              c.counterparty && <>With <span className="font-medium text-fg">{c.counterparty}</span></>,
              c.contractValue !== null && formatCompactINR(c.contractValue),
              c.expiryDate && `Ends ${formatDate(c.expiryDate)}`,
            ]
              .filter(Boolean)
              .map((part, i) => (
                <span key={i}>
                  {i > 0 && ' · '}
                  {part}
                </span>
              ))}
          </p>
        </div>

        <div className="flex shrink-0 flex-wrap gap-2">
          <Link to={`/assistant?contract=${c.id}`} aria-disabled={processing} className={processing ? 'pointer-events-none' : undefined} tabIndex={processing ? -1 : undefined}>
            <Button variant="outline" leftIcon={<Bot className="size-4" />} disabled={processing}>
              Ask AI
            </Button>
          </Link>
          <Link to={`/reports?contract=${c.id}`} className={processing ? 'pointer-events-none' : undefined} tabIndex={processing ? -1 : undefined}>
            <Button leftIcon={<FileBarChart className="size-4" />} disabled={processing}>
              Generate report
            </Button>
          </Link>
          <DropdownMenu
            items={menu}
            trigger={(props) => (
              <Button {...props} variant="outline" size="icon" aria-label="More actions">
                <MoreHorizontal className="size-4" />
              </Button>
            )}
          />
        </div>
      </div>
    </div>
  )
}
