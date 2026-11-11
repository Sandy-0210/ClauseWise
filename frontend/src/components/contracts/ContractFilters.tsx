import { useEffect, useState } from 'react'
import { Search, Star, X } from 'lucide-react'
import { Button, Input, Select, Tabs } from '@/components/ui'
import { useDebounce } from '@/hooks/useDebounce'
import type { useContractQuery } from '@/hooks/useContractQuery'
import { contractTypeLabels } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { StatusTab } from '@/services/contracts'

type QueryApi = ReturnType<typeof useContractQuery>

const tabLabels: Record<StatusTab, string> = {
  all: 'All',
  active: 'Active',
  expiring_soon: 'Expiring soon',
  expired: 'Expired',
  archived: 'Archived',
}

const typeOptions = [
  { value: 'all', label: 'All types' },
  ...Object.entries(contractTypeLabels).map(([value, label]) => ({ value, label })),
]

const riskOptions = [
  { value: 'all', label: 'Any risk' },
  { value: 'critical', label: 'Critical' },
  { value: 'high', label: 'High' },
  { value: 'medium', label: 'Medium' },
  { value: 'low', label: 'Low' },
]

/** Sort field + direction combined into one dropdown value, e.g. "expiryDate:asc". */
const sortOptions = [
  { value: 'createdAt:desc', label: 'Newest first' },
  { value: 'createdAt:asc', label: 'Oldest first' },
  { value: 'expiryDate:asc', label: 'Expiry: soonest' },
  { value: 'riskScore:desc', label: 'Risk: highest' },
  { value: 'contractValue:desc', label: 'Value: highest' },
  { value: 'title:asc', label: 'Title: A–Z' },
]

interface Props extends QueryApi {
  statusCounts: Record<StatusTab, number> | null
}

export function ContractFilters({ query, update, clearFilters, hasFilters, statusCounts }: Props) {
  // The input shows every keystroke instantly; the URL (and the search) update after a 300 ms pause.
  const [text, setText] = useState(query.search)
  const debounced = useDebounce(text)

  useEffect(() => {
    if (debounced !== query.search) update({ search: debounced })
    // We only want to react when the *debounced text* changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced])

  // If the URL changes from outside (top-bar search, Clear filters, Back button), show it in the box.
  useEffect(() => {
    setText(query.search)
  }, [query.search])

  const sortValue = `${query.sortBy}:${query.order}`
  const sortKnown = sortOptions.some((o) => o.value === sortValue)

  return (
    <div className="space-y-4">
      <Tabs
        value={query.status}
        onChange={(v) => update({ status: v as StatusTab })}
        tabs={(Object.keys(tabLabels) as StatusTab[]).map((t) => ({
          value: t,
          label: tabLabels[t],
          count: statusCounts?.[t],
        }))}
      />

      <div className="flex flex-col gap-3 xl:flex-row xl:items-center">
        <div className="xl:w-72">
          <Input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Search title, party, or type…"
            aria-label="Search contracts"
            leftIcon={<Search />}
            rightSlot={
              text && (
                <button onClick={() => setText('')} className="cursor-pointer rounded-md p-1.5 text-fg-subtle hover:bg-surface-muted hover:text-fg" aria-label="Clear search">
                  <X className="size-4" />
                </button>
              )
            }
          />
        </div>

        <div className="grid grid-cols-2 gap-3 sm:flex sm:flex-wrap sm:items-center">
          <div className="sm:w-44">
            <Select aria-label="Contract type" value={query.contractType} onChange={(e) => update({ contractType: e.target.value as typeof query.contractType })} options={typeOptions} />
          </div>
          <div className="sm:w-36">
            <Select aria-label="Risk level" value={query.riskLevel} onChange={(e) => update({ riskLevel: e.target.value as typeof query.riskLevel })} options={riskOptions} />
          </div>
          <div className="sm:w-44">
            <Select
              aria-label="Sort by"
              value={sortKnown ? sortValue : 'custom'}
              onChange={(e) => {
                const [sortBy, order] = e.target.value.split(':') as [typeof query.sortBy, typeof query.order]
                update({ sortBy, order })
              }}
              // Clicking a table header can create a combination not in the list — show it honestly.
              options={sortKnown ? sortOptions : [{ value: 'custom', label: 'Custom (table header)' }, ...sortOptions]}
            />
          </div>
          <button
            onClick={() => update({ favoritesOnly: !query.favoritesOnly })}
            aria-pressed={query.favoritesOnly}
            className={cn(
              'inline-flex h-10 cursor-pointer items-center justify-center gap-2 rounded-lg border px-3 text-sm font-medium transition-colors',
              query.favoritesOnly ? 'border-warning/40 bg-warning-soft text-warning-soft-fg' : 'border-border bg-surface text-fg-muted hover:bg-surface-muted hover:text-fg',
            )}
          >
            <Star className={cn('size-4', query.favoritesOnly && 'fill-current')} aria-hidden /> Favourites
          </button>
        </div>

        {hasFilters && (
          <Button variant="ghost" size="sm" onClick={clearFilters} leftIcon={<X className="size-4" />} className="self-start xl:ml-auto xl:self-center">
            Clear filters
          </Button>
        )}
      </div>
    </div>
  )
}
