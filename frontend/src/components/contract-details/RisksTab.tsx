import { useState } from 'react'
import { Info, Lightbulb, ShieldCheck } from 'lucide-react'
import { Badge, Card, EmptyState, RiskBadge, Select } from '@/components/ui'
import { reviewStatusLabels, riskCategoryLabels } from '@/lib/labels'
import { cn } from '@/lib/utils'
import type { ContractDetails, RiskLevel, RiskReviewStatus } from '@/types'
import { PageRef } from './PageRef'

interface Props {
  data: ContractDetails
  onOpenPage: (page: number) => void
  onChangeStatus: (riskId: number, status: RiskReviewStatus) => void
}

const ORDER: RiskLevel[] = ['critical', 'high', 'medium', 'low']
const stripe: Record<RiskLevel, string> = {
  critical: 'before:bg-risk-critical',
  high: 'before:bg-risk-high',
  medium: 'before:bg-risk-medium',
  low: 'before:bg-risk-low',
}

const statusOptions = (Object.keys(reviewStatusLabels) as RiskReviewStatus[]).map((v) => ({ value: v, label: reviewStatusLabels[v] }))

export function RisksTab({ data, onOpenPage, onChangeStatus }: Props) {
  const [showClosed, setShowClosed] = useState(true)
  const clauseTitle = new Map(data.clauses.map((c) => [c.id, c.title]))
  const sorted = [...data.risks].sort((a, b) => ORDER.indexOf(a.severity) - ORDER.indexOf(b.severity))
  const visible = showClosed ? sorted : sorted.filter((r) => r.reviewStatus === 'open')
  const open = data.risks.filter((r) => r.reviewStatus === 'open').length

  return (
    <div className="space-y-4">
      {/* Disclaimer required by the requirements (FR-5.4). */}
      <div className="flex gap-3 rounded-xl border border-info/30 bg-info-soft px-4 py-3 text-sm text-info-soft-fg">
        <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
        <p>These are potential risks spotted by AI — preliminary assistance, not legal advice. For important decisions, consult a lawyer.</p>
      </div>

      {data.risks.length === 0 ? (
        <Card>
          <EmptyState icon={<ShieldCheck />} title="No significant risks found" description="The AI didn't flag anything unusual in this contract. It's still worth reading the key clauses." />
        </Card>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-fg-muted">
              <span className="font-medium text-fg">{open}</span> open of {data.risks.length} risk{data.risks.length > 1 ? 's' : ''}
            </p>
            <label className="flex cursor-pointer items-center gap-2 text-sm text-fg-muted">
              <input type="checkbox" className="size-4 accent-primary" checked={showClosed} onChange={(e) => setShowClosed(e.target.checked)} />
              Show reviewed & dismissed
            </label>
          </div>

          {visible.length === 0 ? (
            <Card>
              <EmptyState icon={<ShieldCheck />} title="All risks reviewed" description="Nothing left open. Tick “Show reviewed & dismissed” to see them again." />
            </Card>
          ) : (
            <div className="space-y-3">
              {visible.map((r) => {
                const closed = r.reviewStatus !== 'open'
                return (
                  <Card
                    key={r.id}
                    // Coloured left stripe = severity at a glance (always paired with the text badge).
                    className={cn('relative overflow-hidden p-5 pl-6 before:absolute before:inset-y-0 before:left-0 before:w-1', stripe[r.severity], closed && 'opacity-70')}
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <RiskBadge level={r.severity} />
                      <Badge>{riskCategoryLabels[r.category]}</Badge>
                      <PageRef page={r.pageNumber} onOpen={onOpenPage} />
                      <div className="ml-auto w-36">
                        <Select
                          aria-label={`Review status for ${r.title}`}
                          value={r.reviewStatus}
                          onChange={(e) => onChangeStatus(r.id, e.target.value as RiskReviewStatus)}
                          options={statusOptions}
                          className="h-8 text-xs"
                        />
                      </div>
                    </div>
                    <h3 className={cn('mt-3 font-semibold', closed && 'line-through decoration-fg-subtle')}>{r.title}</h3>
                    {r.clauseId && clauseTitle.get(r.clauseId) && <p className="mt-0.5 text-xs text-fg-subtle">From clause: {clauseTitle.get(r.clauseId)}</p>}
                    <p className="mt-2 text-sm leading-relaxed text-fg">{r.explanation}</p>
                    <div className="mt-3 flex gap-2.5 rounded-lg bg-surface-muted px-3 py-2.5 text-sm">
                      <Lightbulb className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
                      <p>
                        <span className="font-medium">What you can do: </span>
                        <span className="text-fg-muted">{r.recommendation}</span>
                      </p>
                    </div>
                  </Card>
                )
              })}
            </div>
          )}
        </>
      )}
    </div>
  )
}
