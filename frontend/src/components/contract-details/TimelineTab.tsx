import { BellPlus, CalendarCheck, CalendarX, Flag, IndianRupee, RefreshCw, Bell } from 'lucide-react'
import { Button, Card } from '@/components/ui'
import { daysUntil, formatDate, formatDueIn } from '@/lib/format'
import { buildTimeline, type TimelineEvent } from '@/lib/timeline'
import { cn } from '@/lib/utils'
import type { ContractDetails } from '@/types'

const kindIcon = { start: Flag, payment: IndianRupee, notice: RefreshCw, expiry: CalendarX, reminder: Bell }

export function TimelineTab({ data, onRemind }: { data: ContractDetails; onRemind: (event?: TimelineEvent) => void }) {
  const events = buildTimeline(data)
  const firstFuture = events.findIndex((e) => daysUntil(e.date) >= 0)

  return (
    <Card className="p-5">
      <div className="mb-5 flex items-center justify-between gap-3">
        <div>
          <h3 className="font-semibold">Key dates</h3>
          <p className="text-sm text-fg-muted">Everything with a date, in order. Set a reminder for anything you must act on.</p>
        </div>
        <Button variant="outline" size="sm" leftIcon={<BellPlus className="size-3.5" />} onClick={() => onRemind()}>
          Add reminder
        </Button>
      </div>

      <ol className="relative">
        {events.map((e, i) => {
          const Icon = kindIcon[e.kind]
          const past = daysUntil(e.date) < 0
          return (
            // Key = position + kind + date. date+title alone collided when a reminder was created from an
            // event (same date, same title) — React needs every key in a list to be unique.
            <li key={`${i}-${e.kind}-${e.date}`} className="relative flex gap-4 pb-6 last:pb-0">
              {/* "Today" divider between the past and future events. */}
              {i === firstFuture && i > 0 && (
                <span className="absolute -top-3 left-12 right-0 flex items-center gap-2 text-[11px] font-semibold tracking-wide text-primary uppercase" aria-hidden>
                  Today <span className="h-px flex-1 bg-primary/40" />
                </span>
              )}
              {i < events.length - 1 && <span className="absolute top-9 bottom-0 left-[17px] w-px bg-border" aria-hidden />}
              <span
                className={cn(
                  'relative z-10 flex size-9 shrink-0 items-center justify-center rounded-full ring-4 ring-surface',
                  past ? 'bg-surface-muted text-fg-subtle' : e.kind === 'notice' || e.kind === 'expiry' ? 'bg-warning-soft text-warning-soft-fg' : 'bg-primary-soft text-primary-soft-fg',
                )}
              >
                {past ? <CalendarCheck className="size-4" aria-hidden /> : <Icon className="size-4" aria-hidden />}
              </span>
              <div className="flex min-w-0 flex-1 flex-wrap items-start justify-between gap-x-4 gap-y-1 pt-1">
                <div className={cn('min-w-0', past && 'text-fg-muted')}>
                  <p className="text-sm font-medium">{e.title}</p>
                  <p className="text-xs text-fg-muted">{e.detail}</p>
                </div>
                <div className="flex items-center gap-3">
                  <div className="text-right">
                    <p className="text-sm tabular-nums">{formatDate(e.date)}</p>
                    <p className={cn('text-xs', past ? 'text-fg-subtle' : 'text-fg-muted')}>{formatDueIn(e.date).replace('overdue', 'ago')}</p>
                  </div>
                  {!past && e.kind !== 'reminder' && (
                    <button
                      onClick={() => onRemind(e)}
                      aria-label={`Set a reminder for: ${e.title}`}
                      title="Set a reminder"
                      className="flex size-8 cursor-pointer items-center justify-center rounded-lg text-fg-subtle hover:bg-surface-muted hover:text-fg"
                    >
                      <BellPlus className="size-4" />
                    </button>
                  )}
                </div>
              </div>
            </li>
          )
        })}
      </ol>
    </Card>
  )
}
