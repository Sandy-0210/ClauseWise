import { Link } from 'react-router-dom'
import { contractTypeLabels } from '@/lib/format'
import type { ContractType } from '@/types'

/**
 * Ranked horizontal bars — the clearest way to compare amounts across categories.
 * One series, so one colour and no legend; the card title says what is measured.
 * Plain HTML/CSS is enough here (no chart library needed for simple bars).
 */
export function ContractsByType({ data }: { data: { type: ContractType; count: number }[] }) {
  const max = Math.max(...data.map((d) => d.count), 1)
  return (
    <ul className="space-y-3">
      {data.map((d) => (
        <li key={d.type}>
          <Link
            to={`/contracts?type=${d.type}`}
            className="group -mx-2 block rounded-lg px-2 py-1 hover:bg-surface-muted"
            title={`${contractTypeLabels[d.type]}: ${d.count} contract${d.count === 1 ? '' : 's'}`}
          >
            <div className="mb-1.5 flex items-center justify-between text-sm">
              <span className="text-fg-muted group-hover:text-fg">{contractTypeLabels[d.type]}</span>
              <span className="font-medium text-fg tabular-nums">{d.count}</span>
            </div>
            {/* Track + bar: square at the start (baseline), 4px-rounded at the data end. */}
            <div className="h-2 rounded-r bg-surface-muted">
              <div className="h-2 rounded-r bg-primary" style={{ width: `${(d.count / max) * 100}%` }} />
            </div>
          </Link>
        </li>
      ))}
    </ul>
  )
}
