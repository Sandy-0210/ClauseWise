import { useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { CalendarClock, Check, IndianRupee, RefreshCw, FileSearch, BellRing, PartyPopper } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge, type BadgeVariant } from '@/components/ui'
import { daysUntil, formatDate, formatDueIn } from '@/lib/format'
import type { DashboardData } from '@/services/dashboard'
import type { ReminderType } from '@/types'

const typeIcon: Record<ReminderType, typeof CalendarClock> = {
  expiry: CalendarClock,
  renewal_notice: RefreshCw,
  payment: IndianRupee,
  review: FileSearch,
  custom: BellRing,
}

/** Overdue = danger, due within a week = warning, later = neutral. Always paired with text, never colour alone. */
function urgency(dueDate: string): BadgeVariant {
  const d = daysUntil(dueDate)
  if (d < 0) return 'danger'
  if (d <= 7) return 'warning'
  return 'neutral'
}

interface Props {
  items: DashboardData['upcomingDeadlines']
  onComplete: (id: number) => Promise<void>
}

export function UpcomingDeadlines({ items, onComplete }: Props) {
  const [busyId, setBusyId] = useState<number | null>(null)

  if (items.length === 0) {
    return (
      <div className="flex flex-col items-center py-10 text-center">
        <PartyPopper className="mb-3 size-8 text-success" aria-hidden />
        <p className="font-medium">All caught up</p>
        <p className="mt-1 text-sm text-fg-muted">No deadlines in the next 30 days.</p>
      </div>
    )
  }

  return (
    <ul className="-mx-5 divide-y divide-border">
      {/* AnimatePresence animates an item out when it is marked done. */}
      <AnimatePresence initial={false}>
        {items.map((r) => {
          const Icon = typeIcon[r.reminderType]
          return (
            <motion.li
              key={r.id}
              layout
              exit={{ opacity: 0, height: 0 }}
              transition={{ duration: 0.2 }}
              className="flex items-center gap-3 overflow-hidden px-5 py-3"
            >
              <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-surface-muted text-fg-muted">
                <Icon className="size-4" aria-hidden />
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-fg">{r.title}</p>
                {r.contractId && r.contractTitle ? (
                  <Link to={`/contracts/${r.contractId}`} className="block truncate text-xs text-fg-muted hover:text-primary hover:underline">
                    {r.contractTitle}
                  </Link>
                ) : (
                  <p className="text-xs text-fg-muted">General reminder</p>
                )}
                {/* On phones the due badge sits under the title instead of in its own column. */}
                <Badge variant={urgency(r.dueDate)} className="mt-1.5 sm:hidden">
                  {formatDueIn(r.dueDate)}
                </Badge>
              </div>
              <div className="hidden shrink-0 flex-col items-end gap-1 sm:flex">
                <Badge variant={urgency(r.dueDate)}>{formatDueIn(r.dueDate)}</Badge>
                <span className="text-xs text-fg-subtle">{formatDate(r.dueDate)}</span>
              </div>
              <button
                onClick={async () => {
                  setBusyId(r.id)
                  await onComplete(r.id)
                  setBusyId(null)
                }}
                disabled={busyId === r.id}
                aria-label={`Mark "${r.title}" as done`}
                title="Mark as done"
                className="flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-lg border border-border text-fg-subtle transition-colors hover:border-success hover:bg-success-soft hover:text-success-soft-fg disabled:opacity-50"
              >
                <Check className="size-4" />
              </button>
            </motion.li>
          )
        })}
      </AnimatePresence>
    </ul>
  )
}
