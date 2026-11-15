import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Lightbulb } from 'lucide-react'
import { Badge, Card, RiskBadge, Select } from '@/components/ui'
import { PageRef } from '@/components/contract-details/PageRef'
import { reviewStatusLabels, riskCategoryLabels } from '@/lib/labels'
import { cn } from '@/lib/utils'
import type { RiskAssessment, RiskLevel, RiskReviewStatus } from '@/types'

const stripe: Record<RiskLevel, string> = {
  critical: 'before:bg-risk-critical',
  high: 'before:bg-risk-high',
  medium: 'before:bg-risk-medium',
  low: 'before:bg-risk-low',
}

const statusOptions = (Object.keys(reviewStatusLabels) as RiskReviewStatus[]).map((v) => ({ value: v, label: reviewStatusLabels[v] }))

interface Props {
  risk: RiskAssessment
  clauseTitle?: string | null
  /** Shown on the portfolio page so you know which contract the risk belongs to. */
  contract?: { id: number; title: string }
  onOpenPage: (page: number) => void
  onChangeStatus: (status: RiskReviewStatus) => void
  /** Extra links/buttons at the bottom (e.g. "Ask AI"). */
  footer?: ReactNode
}

/**
 * One AI-flagged risk. Used on a contract's Risks tab and on the portfolio Risk Analysis page,
 * so both always look and behave the same.
 */
export function RiskCard({ risk: r, clauseTitle, contract, onOpenPage, onChangeStatus, footer }: Props) {
  const closed = r.reviewStatus !== 'open'
  return (
    <Card
      // Coloured left stripe = severity at a glance (always paired with the text badge, never colour alone).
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
            onChange={(e) => onChangeStatus(e.target.value as RiskReviewStatus)}
            options={statusOptions}
            className="h-8 text-xs"
          />
        </div>
      </div>
      <h3 className={cn('mt-3 font-semibold', closed && 'line-through decoration-fg-subtle')}>{r.title}</h3>
      {/* Two separate pieces that wrap independently (a " · " separator dangled at line ends on phones). */}
      <p className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-fg-subtle">
        {contract && (
          <Link to={`/contracts/${contract.id}?tab=risks`} className="font-medium text-fg-muted hover:text-primary hover:underline">
            {contract.title}
          </Link>
        )}
        {clauseTitle && <span>From clause: {clauseTitle}</span>}
      </p>
      <p className="mt-2 text-sm leading-relaxed text-fg">{r.explanation}</p>
      {r.recommendation && (
        <div className="mt-3 flex gap-2.5 rounded-lg bg-surface-muted px-3 py-2.5 text-sm">
          <Lightbulb className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
          <p>
            <span className="font-medium">What you can do: </span>
            <span className="text-fg-muted">{r.recommendation}</span>
          </p>
        </div>
      )}
      {footer && <div className="mt-3 flex flex-wrap gap-x-4 gap-y-2 text-sm">{footer}</div>}
    </Card>
  )
}
