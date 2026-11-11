import { Link } from 'react-router-dom'
import { riskCategoryLabels } from '@/lib/labels'
import { cn } from '@/lib/utils'
import type { RiskyContract } from '@/services/risks'
import type { RiskCategory, RiskLevel } from '@/types'

const LEVELS: { level: RiskLevel; label: string; swatch: string }[] = [
  { level: 'critical', label: 'Critical', swatch: 'bg-risk-critical' },
  { level: 'high', label: 'High', swatch: 'bg-risk-high' },
  { level: 'medium', label: 'Medium', swatch: 'bg-risk-medium' },
  { level: 'low', label: 'Low', swatch: 'bg-risk-low' },
]

/**
 * Four stat tiles — one per severity — that double as a filter.
 * A tile is a toggle button (aria-pressed): click to show only that severity, click again to clear.
 */
export function SeverityTiles({ counts, active, onSelect }: { counts: Record<RiskLevel, number>; active: RiskLevel | 'all'; onSelect: (l: RiskLevel | 'all') => void }) {
  return (
    <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4" role="group" aria-label="Filter by severity">
      {LEVELS.map(({ level, label, swatch }) => {
        const on = active === level
        return (
          <button
            key={level}
            onClick={() => onSelect(on ? 'all' : level)}
            aria-pressed={on}
            className={cn(
              'cursor-pointer rounded-2xl border bg-surface p-4 text-left shadow-card transition-colors',
              on ? 'border-primary ring-2 ring-primary/20' : 'border-border hover:border-border-strong',
            )}
          >
            <span className="flex items-center gap-2 text-sm text-fg-muted">
              <span className={cn('size-2.5 rounded-sm', swatch)} aria-hidden /> {label}
            </span>
            <span className="mt-2 block text-3xl font-semibold tracking-tight">{counts[level]}</span>
            <span className="mt-0.5 block text-xs text-fg-muted">open risk{counts[level] === 1 ? '' : 's'}</span>
          </button>
        )
      })}
    </div>
  )
}

/** Ranked bars: which kinds of risk come up most. One series → one colour, no legend. */
export function CategoryBars({ counts, active, onSelect }: { counts: [RiskCategory, number][]; active: RiskCategory | 'all'; onSelect: (c: RiskCategory | 'all') => void }) {
  const max = Math.max(1, ...counts.map(([, n]) => n))
  if (counts.length === 0) return <p className="text-sm text-fg-muted">No open risks.</p>
  return (
    <ul className="space-y-2.5">
      {counts.map(([cat, n]) => {
        const on = active === cat
        return (
          <li key={cat}>
            <button
              onClick={() => onSelect(on ? 'all' : cat)}
              aria-pressed={on}
              className={cn('group -mx-2 block w-[calc(100%+1rem)] cursor-pointer rounded-lg px-2 py-1 text-left', on ? 'bg-primary-soft/60' : 'hover:bg-surface-muted')}
            >
              <span className="mb-1.5 flex items-center justify-between text-sm">
                <span className={on ? 'font-medium text-fg' : 'text-fg-muted group-hover:text-fg'}>{riskCategoryLabels[cat]}</span>
                <span className="font-medium tabular-nums">{n}</span>
              </span>
              <span className="block h-2 rounded-r bg-surface-muted">
                <span className="block h-2 rounded-r bg-primary" style={{ width: `${(n / max) * 100}%` }} />
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}

const meter: Record<RiskLevel, string> = { low: 'bg-risk-low', medium: 'bg-risk-medium', high: 'bg-risk-high', critical: 'bg-risk-critical' }

/** Contracts with the highest risk score, each with a 0–100 meter. */
export function RiskiestContracts({ contracts }: { contracts: RiskyContract[] }) {
  return (
    <ol className="space-y-3">
      {contracts.map((c, i) => (
        <li key={c.id}>
          <Link to={`/contracts/${c.id}?tab=risks`} className="group -mx-2 flex items-center gap-3 rounded-lg px-2 py-1.5 hover:bg-surface-muted">
            <span className="w-4 text-xs text-fg-subtle tabular-nums">{i + 1}</span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm font-medium group-hover:text-primary">{c.title}</span>
              <span className="mt-1 flex items-center gap-2">
                <span className="h-1.5 flex-1 rounded-full bg-surface-muted">
                  <span className={cn('block h-1.5 rounded-full', meter[c.riskLevel])} style={{ width: `${c.riskScore}%` }} />
                </span>
                <span className="w-7 text-right text-xs font-medium tabular-nums">{c.riskScore}</span>
              </span>
            </span>
            <span className="text-xs text-fg-muted">{c.openRisks} open</span>
          </Link>
        </li>
      ))}
    </ol>
  )
}
