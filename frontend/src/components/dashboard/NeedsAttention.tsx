import { ChevronRight } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { RiskBadge } from '@/components/ui'
import { contractTypeLabels, formatDate } from '@/lib/format'
import type { Contract, RiskLevel } from '@/types'

const scoreBar: Record<RiskLevel, string> = {
  low: 'bg-risk-low',
  medium: 'bg-risk-medium',
  high: 'bg-risk-high',
  critical: 'bg-risk-critical',
}

/** Small 0–100 meter + the number. The number carries the value; the bar is a visual aid. */
function ScoreMeter({ score, level }: { score: number; level: RiskLevel }) {
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-16 rounded-full bg-surface-muted">
        <div className={`h-1.5 rounded-full ${scoreBar[level]}`} style={{ width: `${score}%` }} />
      </div>
      <span className="w-6 text-right text-sm font-medium tabular-nums">{score}</span>
    </div>
  )
}

/**
 * Highest-risk contracts. A real <table> on desktop (good for screen readers and alignment);
 * stacked rows on phones where five columns would not fit.
 */
export function NeedsAttention({ contracts }: { contracts: Contract[] }) {
  const navigate = useNavigate()
  const open = (id: number) => navigate(`/contracts/${id}`)

  return (
    <>
      {/* Desktop / tablet */}
      <div className="-mx-5 hidden overflow-x-auto md:block">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-y border-border bg-surface-muted/60 text-left text-xs font-medium whitespace-nowrap text-fg-subtle">
              <th className="px-5 py-2.5 font-medium">Contract</th>
              <th className="px-3 py-2.5 font-medium">Risk</th>
              <th className="px-3 py-2.5 font-medium">Score</th>
              <th className="px-3 py-2.5 text-right font-medium">Open risks</th>
              <th className="px-3 py-2.5 font-medium">Expires</th>
              <th className="w-10" aria-hidden />
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {contracts.map((c) => (
              <tr
                key={c.id}
                onClick={() => open(c.id)}
                onKeyDown={(e) => e.key === 'Enter' && open(c.id)}
                tabIndex={0}
                className="cursor-pointer transition-colors hover:bg-surface-muted focus-visible:bg-surface-muted"
              >
                <td className="max-w-72 px-5 py-3">
                  <p className="truncate font-medium text-fg">{c.title}</p>
                  <p className="truncate text-xs text-fg-muted">
                    {[contractTypeLabels[c.contractType], c.counterparty].filter(Boolean).join(' · ')}
                  </p>
                </td>
                <td className="px-3 py-3">{c.riskLevel && <RiskBadge level={c.riskLevel} short />}</td>
                <td className="px-3 py-3">{c.riskScore !== null && c.riskLevel && <ScoreMeter score={c.riskScore} level={c.riskLevel} />}</td>
                <td className="px-3 py-3 text-right tabular-nums">{c.openRisks}</td>
                <td className="px-3 py-3 whitespace-nowrap text-fg-muted">{c.expiryDate ? formatDate(c.expiryDate) : 'No end date'}</td>
                <td className="pr-4 text-fg-subtle">
                  <ChevronRight className="size-4" aria-hidden />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Phone */}
      <ul className="-mx-5 divide-y divide-border border-t border-border md:hidden">
        {contracts.map((c) => (
          <li key={c.id}>
            <button onClick={() => open(c.id)} className="flex w-full cursor-pointer items-center gap-3 px-5 py-3 text-left hover:bg-surface-muted">
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">{c.title}</p>
                <p className="mt-1 flex items-center gap-2 text-xs text-fg-muted">
                  {c.riskLevel && <RiskBadge level={c.riskLevel} short />}
                  <span>Score {c.riskScore}</span>·<span>{c.openRisks} open</span>
                </p>
              </div>
              <ChevronRight className="size-4 shrink-0 text-fg-subtle" aria-hidden />
            </button>
          </li>
        ))}
      </ul>
    </>
  )
}
