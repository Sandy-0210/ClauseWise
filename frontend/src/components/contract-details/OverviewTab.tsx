import { useState } from 'react'
import { AlertCircle, BadgeCheck, BellPlus, CalendarClock, ChevronDown, Sparkles } from 'lucide-react'
import { Badge, Button, Card, CardContent, CardHeader } from '@/components/ui'
import { daysUntil, formatDate, formatDueIn } from '@/lib/format'
import { frequencyLabels, reminderTypeLabels } from '@/lib/labels'
import { cn } from '@/lib/utils'
import type { ContractDetails, RiskLevel } from '@/types'
import { PageRef } from './PageRef'

interface Props {
  data: ContractDetails
  onOpenPage: (page: number) => void
  onVerifyEntity: (entityId: number) => void
  onAddReminder: () => void
  onGoToRisks: () => void
}

const LOW_CONFIDENCE = 0.75

const meterColor: Record<RiskLevel, string> = {
  low: 'bg-risk-low',
  medium: 'bg-risk-medium',
  high: 'bg-risk-high',
  critical: 'bg-risk-critical',
}

const inr = (n: number) => `₹${Math.round(n).toLocaleString('en-IN')}`

/** How a key-term value is displayed: normalised value where we have one, else the contract's wording. */
function displayValue(entityType: string, raw: string, normalized: string | null) {
  if (!normalized) return raw
  if (entityType.endsWith('_date')) return formatDate(normalized)
  if (entityType === 'notice_period') return `${normalized} days`
  if (entityType === 'payment_amount') return inr(Number(normalized))
  return raw
}

export function OverviewTab({ data, onOpenPage, onVerifyEntity, onAddReminder, onGoToRisks }: Props) {
  const [showDetailed, setShowDetailed] = useState(false)
  const { contract: c } = data
  const openRisks = data.risks.filter((r) => r.reviewStatus === 'open')
  const upcomingReminders = data.reminders.filter((r) => r.status === 'pending').sort((a, b) => a.dueDate.localeCompare(b.dueDate))

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
      <div className="space-y-4 xl:col-span-2">
        {/* AI summary */}
        <Card>
          <CardHeader
            title={
              <span className="flex items-center gap-2">
                <Sparkles className="size-4 text-primary" aria-hidden /> AI summary
              </span>
            }
            description="Generated from the uploaded document. Check important points against the source."
          />
          <CardContent className="pt-4">
            <p className="text-[15px] leading-relaxed text-fg">{data.executiveSummary}</p>
            {data.detailedSummary.length > 0 && (
              <>
                <button
                  onClick={() => setShowDetailed((s) => !s)}
                  aria-expanded={showDetailed}
                  className="mt-4 flex cursor-pointer items-center gap-1 text-sm font-medium text-primary hover:underline"
                >
                  {showDetailed ? 'Hide' : 'Read'} detailed summary
                  <ChevronDown className={cn('size-4 transition-transform', showDetailed && 'rotate-180')} aria-hidden />
                </button>
                {showDetailed && (
                  <ul className="mt-3 list-disc space-y-2 pl-5 text-sm leading-relaxed text-fg-muted marker:text-fg-subtle">
                    {data.detailedSummary.map((point) => (
                      <li key={point}>{point}</li>
                    ))}
                  </ul>
                )}
              </>
            )}
          </CardContent>
        </Card>

        {/* Key terms (extracted entities) */}
        <Card>
          <CardHeader title="Key terms" description="Extracted by AI. Confirm values you've checked, or use Edit details to correct them." />
          <CardContent className="pt-3">
            <dl className="-mx-5 divide-y divide-border">
              {data.entities.map((e) => {
                const low = e.confidence < LOW_CONFIDENCE && !e.userVerified
                return (
                  <div key={e.id} className="flex flex-col gap-1 px-5 py-3 sm:flex-row sm:items-center sm:gap-4">
                    <dt className="text-sm text-fg-muted sm:w-40 sm:shrink-0">{e.label}</dt>
                    <dd className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-fg">{displayValue(e.entityType, e.rawValue, e.normalizedValue)}</span>
                      <PageRef page={e.pageNumber} onOpen={onOpenPage} />
                      {e.userVerified ? (
                        <Badge variant="success">
                          <BadgeCheck className="size-3" aria-hidden /> Verified
                        </Badge>
                      ) : low ? (
                        <Badge variant="warning" title={`AI confidence ${Math.round(e.confidence * 100)}%`}>
                          <AlertCircle className="size-3" aria-hidden /> Low confidence — please check
                        </Badge>
                      ) : null}
                      {!e.userVerified && (
                        <button onClick={() => onVerifyEntity(e.id)} className="cursor-pointer text-xs font-medium text-primary hover:underline sm:ml-auto">
                          Mark as correct
                        </button>
                      )}
                    </dd>
                  </div>
                )
              })}
            </dl>
          </CardContent>
        </Card>

        {/* Payment obligations */}
        {data.payments.length > 0 && (
          <Card>
            <CardHeader title="Payment obligations" />
            <CardContent className="pt-3">
              <ul className="-mx-5 divide-y divide-border">
                {data.payments.map((p) => (
                  <li key={p.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-3">
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium">{p.description}</p>
                      {p.dueRule && <p className="text-xs text-fg-muted">{p.dueRule}</p>}
                    </div>
                    <Badge>{frequencyLabels[p.frequency]}</Badge>
                    <div className="text-right">
                      <p className="text-sm font-semibold tabular-nums">{inr(p.amount)}</p>
                      {p.nextDueDate && <p className="text-xs text-fg-muted">Next: {formatDate(p.nextDueDate)}</p>}
                    </div>
                    <PageRef page={p.pageNumber} onOpen={onOpenPage} />
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        )}
      </div>

      <div className="space-y-4">
        {/* Risk score meter */}
        <Card>
          <CardHeader title="Risk score" description="Higher = more potential issues" />
          <CardContent className="pt-4">
            {c.riskScore !== null && c.riskLevel ? (
              <>
                <div className="flex items-baseline gap-1">
                  <span className="text-4xl font-semibold tracking-tight">{c.riskScore}</span>
                  <span className="text-sm text-fg-muted">/ 100</span>
                </div>
                <div
                  className="mt-3 h-2 rounded-full bg-surface-muted"
                  role="meter"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={c.riskScore}
                  aria-label="Risk score"
                >
                  <div className={cn('h-2 rounded-full', meterColor[c.riskLevel])} style={{ width: `${c.riskScore}%` }} />
                </div>
                <p className="mt-3 text-sm text-fg-muted">
                  {openRisks.length === 0 ? 'No open risks — nice.' : `${openRisks.length} open risk${openRisks.length > 1 ? 's' : ''} to review.`}
                </p>
                {data.risks.length > 0 && (
                  <Button variant="outline" size="sm" className="mt-4 w-full" onClick={onGoToRisks}>
                    Review risks
                  </Button>
                )}
              </>
            ) : (
              <p className="text-sm text-fg-muted">Not scored yet.</p>
            )}
          </CardContent>
        </Card>

        {/* Reminders for this contract */}
        <Card>
          <CardHeader
            title="Reminders"
            action={
              <Button variant="ghost" size="sm" leftIcon={<BellPlus className="size-4" />} onClick={onAddReminder}>
                Add
              </Button>
            }
          />
          <CardContent className="pt-3">
            {upcomingReminders.length === 0 ? (
              <p className="text-sm text-fg-muted">No reminders yet.</p>
            ) : (
              <ul className="space-y-3">
                {upcomingReminders.map((r) => {
                  const d = daysUntil(r.dueDate)
                  return (
                    <li key={r.id} className="flex gap-3">
                      <CalendarClock className="mt-0.5 size-4 shrink-0 text-fg-subtle" aria-hidden />
                      <div className="min-w-0 flex-1">
                        <p className="text-sm font-medium">{r.title}</p>
                        <p className="text-xs text-fg-muted">
                          {reminderTypeLabels[r.reminderType]} · {formatDate(r.dueDate)}
                        </p>
                      </div>
                      <Badge variant={d < 0 ? 'danger' : d <= 7 ? 'warning' : 'neutral'}>{formatDueIn(r.dueDate)}</Badge>
                    </li>
                  )
                })}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
