import { Star } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Checkbox, RiskBadge } from '@/components/ui'
import { contractTypeLabels, formatCompactINR, formatDate } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { Contract } from '@/types'
import { ContractRowActions, type RowActionHandlers } from './ContractRowActions'
import { ContractStatusBadge } from './ContractStatusBadge'

interface Props extends RowActionHandlers {
  contracts: Contract[]
  selected: Set<number>
  onToggleSelect: (id: number) => void
}

/** Phone layout: one card per contract instead of an 8-column table. */
export function ContractCardList({ contracts, selected, onToggleSelect, ...actions }: Props) {
  return (
    <ul className="divide-y divide-border">
      {contracts.map((c) => (
        <li key={c.id} className={cn('flex gap-3 px-4 py-4', selected.has(c.id) && 'bg-primary-soft/40')}>
          <Checkbox className="mt-1" checked={selected.has(c.id)} onChange={() => onToggleSelect(c.id)} aria-label={`Select ${c.title}`} />
          <div className="min-w-0 flex-1">
            <div className="flex items-start gap-1.5">
              <Link to={`/contracts/${c.id}`} className="min-w-0 flex-1 font-medium text-fg hover:text-primary">
                <span className="line-clamp-2">{c.title}</span>
              </Link>
              {c.isFavorite && <Star className="mt-0.5 size-4 shrink-0 fill-warning text-warning" aria-label="Favourite" />}
            </div>
            <p className="mt-0.5 truncate text-xs text-fg-muted">
              {[contractTypeLabels[c.contractType], c.counterparty].filter(Boolean).join(' · ')}
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-1.5">
              <ContractStatusBadge status={c.status} />
              {c.riskLevel && <RiskBadge level={c.riskLevel} short />}
            </div>
            <p className="mt-2 text-xs text-fg-muted">
              {c.contractValue !== null && <span className="font-medium text-fg">{formatCompactINR(c.contractValue)}</span>}
              {c.contractValue !== null && ' · '}
              {c.expiryDate ? `Expires ${formatDate(c.expiryDate)}` : 'No end date'}
            </p>
          </div>
          <ContractRowActions contract={c} {...actions} />
        </li>
      ))}
    </ul>
  )
}
