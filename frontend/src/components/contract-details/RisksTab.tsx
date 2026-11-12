import { useState } from 'react'
import { Info, ShieldCheck } from 'lucide-react'
import { Card, EmptyState } from '@/components/ui'
import { RiskCard } from '@/components/risk/RiskCard'
import type { ContractDetails, RiskLevel, RiskReviewStatus } from '@/types'

interface Props {
  data: ContractDetails
  onOpenPage: (page: number) => void
  onChangeStatus: (riskId: number, status: RiskReviewStatus) => void
}

const ORDER: RiskLevel[] = ['critical', 'high', 'medium', 'low']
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
              {visible.map((r) => (
                <RiskCard
                  key={r.id}
                  risk={r}
                  clauseTitle={r.clauseId ? clauseTitle.get(r.clauseId) : null}
                  onOpenPage={onOpenPage}
                  onChangeStatus={(status) => onChangeStatus(r.id, status)}
                />
              ))}
            </div>
          )}
        </>
      )}
    </div>
  )
}
