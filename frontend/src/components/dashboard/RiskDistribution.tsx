import { Link } from 'react-router-dom'
import type { RiskLevel } from '@/types'

const meta: Record<RiskLevel, { label: string; bar: string; ink: string }> = {
  critical: { label: 'Critical', bar: 'bg-risk-critical', ink: 'text-[var(--risk-critical-ink)]' },
  high: { label: 'High', bar: 'bg-risk-high', ink: 'text-[var(--risk-high-ink)]' },
  medium: { label: 'Medium', bar: 'bg-risk-medium', ink: 'text-[var(--risk-medium-ink)]' },
  low: { label: 'Low', bar: 'bg-risk-low', ink: 'text-[var(--risk-low-ink)]' },
}

/**
 * Part-to-whole view of contract risk levels, drawn as one segmented bar.
 * Why not a pie chart? People compare lengths far more accurately than angles,
 * and a single bar stays readable on a phone.
 * Each segment's width = its share of all analysed contracts.
 */
export function RiskDistribution({ data }: { data: { level: RiskLevel; count: number }[] }) {
  const total = data.reduce((sum, d) => sum + d.count, 0)
  const parts = data.filter((d) => d.count > 0)

  return (
    <div>
      <div className="flex items-baseline gap-2">
        <span className="text-3xl font-semibold tracking-tight">{total}</span>
        <span className="text-sm text-fg-muted">contracts analysed</span>
      </div>

      {/* The bar. gap-0.5 = the 2px surface gap that separates neighbouring segments. */}
      <div
        className="mt-4 flex h-7 gap-0.5"
        role="img"
        aria-label={`Risk distribution: ${data.map((d) => `${meta[d.level].label} ${d.count}`).join(', ')}`}
      >
        {parts.map((d) => {
          const share = d.count / total
          return (
            <div
              key={d.level}
              className={`flex items-center rounded px-2 text-xs font-semibold ${meta[d.level].bar} ${meta[d.level].ink}`}
              style={{ width: `${share * 100}%` }}
              title={`${meta[d.level].label}: ${d.count} contract${d.count === 1 ? '' : 's'} (${Math.round(share * 100)}%)`}
            >
              {/* Print the share only when the segment is wide enough to hold it. */}
              {share >= 0.12 && `${Math.round(share * 100)}%`}
            </div>
          )
        })}
      </div>

      {/* Legend doubles as the table view: name, count, and a link to the filtered list. */}
      <ul className="mt-5 divide-y divide-border">
        {data.map((d) => (
          <li key={d.level}>
            <Link
              to={`/risk-analysis?level=${d.level}`}
              className="-mx-2 flex items-center gap-3 rounded-lg px-2 py-2 text-sm hover:bg-surface-muted"
            >
              <span className={`size-2.5 rounded-sm ${meta[d.level].bar}`} aria-hidden />
              <span className="flex-1 text-fg-muted">{meta[d.level].label}</span>
              <span className="font-medium text-fg tabular-nums">{d.count}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}
