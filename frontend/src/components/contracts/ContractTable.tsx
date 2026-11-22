import { ArrowDown, ArrowUp, ArrowUpDown, Star } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { Checkbox, RiskBadge } from '@/components/ui'
import { contractTypeLabels, daysUntil, formatCompactINR, formatDate } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { SortField, SortOrder } from '@/services/contracts'
import type { Contract } from '@/types'
import { ContractRowActions, type RowActionHandlers } from './ContractRowActions'
import { ContractStatusBadge } from './ContractStatusBadge'

interface Props extends RowActionHandlers {
  contracts: Contract[]
  selected: Set<number>
  onToggleSelect: (id: number) => void
  onToggleSelectAll: () => void
  sortBy: SortField
  order: SortOrder
  onSort: (field: SortField) => void
}

/** A column header that sorts when clicked. aria-sort tells screen readers the current order. */
function SortHeader({ field, label, sortBy, order, onSort, className }: { field: SortField; label: string; className?: string } & Pick<Props, 'sortBy' | 'order' | 'onSort'>) {
  const active = sortBy === field
  const Icon = !active ? ArrowUpDown : order === 'asc' ? ArrowUp : ArrowDown
  return (
    <th scope="col" aria-sort={active ? (order === 'asc' ? 'ascending' : 'descending') : 'none'} className={cn('px-2 py-2.5 font-medium xl:px-3', className)}>
      <button onClick={() => onSort(field)} className={cn('inline-flex cursor-pointer items-center gap-1 rounded hover:text-fg', active && 'text-fg')}>
        {label}
        <Icon className={cn('size-3.5', !active && 'opacity-50')} aria-hidden />
      </button>
    </th>
  )
}

/** "In 12 days" under the date when a contract ends soon, so urgency is visible without reading dates. */
function ExpiryCell({ date }: { date: string | null }) {
  if (!date) return <span className="text-fg-subtle">No end date</span>
  const d = daysUntil(date)
  return (
    <div>
      <p className="text-fg">{formatDate(date)}</p>
      {d >= 0 && d <= 60 && <p className={cn('text-xs', d <= 30 ? 'text-warning-soft-fg' : 'text-fg-subtle')}>in {d} days</p>}
      {d < 0 && <p className="text-xs text-fg-subtle">{-d} days ago</p>}
    </div>
  )
}

export function ContractTable({ contracts, selected, onToggleSelect, onToggleSelectAll, sortBy, order, onSort, ...actions }: Props) {
  const navigate = useNavigate()
  const allSelected = contracts.length > 0 && contracts.every((c) => selected.has(c.id))
  const someSelected = !allSelected && contracts.some((c) => selected.has(c.id))
  const sortProps = { sortBy, order, onSort }

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[680px] text-sm">
        <thead>
          <tr className="border-b border-border bg-surface-muted/60 text-left text-xs whitespace-nowrap text-fg-subtle">
            <th scope="col" className="w-10 py-2.5 pl-5">
              <Checkbox checked={allSelected} indeterminate={someSelected} onChange={onToggleSelectAll} aria-label="Select all contracts on this page" />
            </th>
            <th scope="col" className="w-8" aria-label="Favourite" />
            <SortHeader field="title" label="Contract" {...sortProps} className="pl-1" />
            <th scope="col" className="px-2 py-2.5 font-medium xl:px-3">Status</th>
            <SortHeader field="riskScore" label="Risk" {...sortProps} />
            <SortHeader field="contractValue" label="Value" {...sortProps} className="text-right" />
            <SortHeader field="expiryDate" label="Expires" {...sortProps} />
            <th scope="col" className="w-12" aria-label="Actions" />
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {contracts.map((c) => {
            const isSelected = selected.has(c.id)
            return (
              <tr
                key={c.id}
                onClick={() => navigate(`/contracts/${c.id}`)}
                className={cn('cursor-pointer transition-colors hover:bg-surface-muted/70', isSelected && 'bg-primary-soft/40 hover:bg-primary-soft/60')}
              >
                {/* stopPropagation: clicking these controls must not open the contract. */}
                <td className="py-3 pl-5" onClick={(e) => e.stopPropagation()}>
                  <Checkbox checked={isSelected} onChange={() => onToggleSelect(c.id)} aria-label={`Select ${c.title}`} />
                </td>
                <td onClick={(e) => e.stopPropagation()}>
                  <button
                    onClick={() => actions.onToggleFavorite(c)}
                    aria-pressed={c.isFavorite}
                    aria-label={c.isFavorite ? `Remove ${c.title} from favourites` : `Add ${c.title} to favourites`}
                    className="flex size-7 cursor-pointer items-center justify-center rounded-md hover:bg-surface-muted"
                  >
                    <Star className={cn('size-4', c.isFavorite ? 'fill-warning text-warning' : 'text-fg-subtle')} />
                  </button>
                </td>
                <td className="py-3 pr-3 pl-1">
                  {/* A real link inside the row: keyboard users can Tab to it and press Enter. */}
                  {/* Link handles Ctrl/⌘-click "open in new tab" correctly; stopPropagation avoids a double navigation. */}
                  <Link to={`/contracts/${c.id}`} onClick={(e) => e.stopPropagation()} className="block max-w-44 truncate font-medium text-fg hover:text-primary xl:max-w-80">
                    {c.title}
                  </Link>
                  <p className="max-w-44 truncate text-xs text-fg-muted xl:max-w-80">
                    {[contractTypeLabels[c.contractType], c.counterparty].filter(Boolean).join(' · ')}
                  </p>
                </td>
                <td className="px-2 py-3 xl:px-3">
                  <ContractStatusBadge status={c.status} />
                </td>
                <td className="px-2 py-3 xl:px-3">
                  {c.riskLevel ? (
                    <div className="flex items-center gap-2">
                      <RiskBadge level={c.riskLevel} short />
                      <span className="hidden text-xs text-fg-subtle tabular-nums xl:inline">{c.riskScore}</span>
                    </div>
                  ) : (
                    <span className="text-xs text-fg-subtle">{c.status === 'processing' ? 'Analysing…' : 'Not analysed'}</span>
                  )}
                </td>
                <td className="px-2 py-3 xl:px-3 text-right whitespace-nowrap tabular-nums">
                  {c.contractValue !== null ? formatCompactINR(c.contractValue) : <span className="text-fg-subtle">—</span>}
                </td>
                <td className="px-2 py-3 xl:px-3 whitespace-nowrap">
                  <ExpiryCell date={c.expiryDate} />
                </td>
                <td className="pr-4" onClick={(e) => e.stopPropagation()}>
                  <ContractRowActions contract={c} {...actions} />
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
