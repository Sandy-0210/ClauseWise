import { Link } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { AlarmClockPlus, CalendarClock, Check, IndianRupee, MoreHorizontal, Pencil, RefreshCw, FileSearch, BellRing, Trash2, Undo2, Wand2 } from 'lucide-react'
import { Badge, DropdownMenu } from '@/components/ui'
import { daysUntil, formatDate, formatDueIn } from '@/lib/format'
import { reminderTypeLabels } from '@/lib/labels'
import { cn } from '@/lib/utils'
import type { ReminderRow } from '@/services/reminders'
import type { ReminderType } from '@/types'

const typeIcon: Record<ReminderType, typeof CalendarClock> = {
  expiry: CalendarClock,
  renewal_notice: RefreshCw,
  payment: IndianRupee,
  review: FileSearch,
  custom: BellRing,
}

export interface ReminderHandlers {
  onToggleComplete: (r: ReminderRow) => void
  onEdit: (r: ReminderRow) => void
  onSnooze: (r: ReminderRow, days: number) => void
  onDelete: (r: ReminderRow) => void
}

function ReminderItem({ r, ...h }: { r: ReminderRow } & ReminderHandlers) {
  const Icon = typeIcon[r.reminderType]
  const done = r.status === 'completed'
  const d = daysUntil(r.dueDate)

  return (
    <motion.li layout initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, height: 0 }} transition={{ duration: 0.18 }} className="flex items-start gap-3 overflow-hidden px-4 py-3 sm:px-5">
      {/* Round "checkbox": a real button with aria-pressed, so it's keyboard- and screen-reader-friendly. */}
      <button
        onClick={() => h.onToggleComplete(r)}
        aria-pressed={done}
        aria-label={done ? `Mark "${r.title}" as not done` : `Mark "${r.title}" as done`}
        className={cn(
          'mt-0.5 flex size-5 shrink-0 cursor-pointer items-center justify-center rounded-full border-2 transition-colors',
          done ? 'border-success bg-success text-white' : 'border-border-strong hover:border-success hover:bg-success-soft',
        )}
      >
        {done && <Check className="size-3" strokeWidth={3} />}
      </button>

      <div className="min-w-0 flex-1">
        <p className={cn('text-sm font-medium', done ? 'text-fg-muted line-through' : 'text-fg')}>{r.title}</p>
        <div className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-fg-muted">
          <span className="inline-flex items-center gap-1">
            <Icon className="size-3.5" aria-hidden /> {reminderTypeLabels[r.reminderType]}
          </span>
          {r.contractId && r.contractTitle ? (
            <Link to={`/contracts/${r.contractId}?tab=timeline`} className="max-w-64 truncate hover:text-primary hover:underline">
              {r.contractTitle}
            </Link>
          ) : (
            <span className="text-fg-subtle">No contract</span>
          )}
          {r.source === 'auto' && (
            <span className="inline-flex items-center gap-1 text-fg-subtle" title="Created automatically from dates the AI found in the contract">
              <Wand2 className="size-3" aria-hidden /> Auto
            </span>
          )}
          {r.priority === 'high' && !done && <Badge variant="danger">High priority</Badge>}
        </div>
      </div>

      <div className="flex shrink-0 items-start gap-1">
        <div className="text-right">
          {done ? (
            <span className="text-xs text-fg-subtle">{formatDate(r.dueDate)}</span>
          ) : (
            <>
              <Badge variant={d < 0 ? 'danger' : d <= 7 ? 'warning' : 'neutral'}>{formatDueIn(r.dueDate)}</Badge>
              <p className="mt-1 hidden text-xs text-fg-subtle sm:block">{formatDate(r.dueDate)}</p>
            </>
          )}
        </div>
        <DropdownMenu
          width={200}
          items={[
            ...(done
              ? [{ label: 'Mark as not done', icon: <Undo2 />, onSelect: () => h.onToggleComplete(r) }]
              : [
                  { label: 'Snooze 1 day', icon: <AlarmClockPlus />, onSelect: () => h.onSnooze(r, 1) },
                  { label: 'Snooze 1 week', icon: <AlarmClockPlus />, onSelect: () => h.onSnooze(r, 7) },
                ]),
            { label: 'Edit', icon: <Pencil />, onSelect: () => h.onEdit(r) },
            'separator',
            { label: 'Delete', icon: <Trash2 />, danger: true, onSelect: () => h.onDelete(r) },
          ]}
          trigger={(props) => (
            <button {...props} aria-label={`Actions for ${r.title}`} className="flex size-8 cursor-pointer items-center justify-center rounded-lg text-fg-subtle hover:bg-surface-muted hover:text-fg aria-expanded:bg-surface-muted">
              <MoreHorizontal className="size-4" />
            </button>
          )}
        />
      </div>
    </motion.li>
  )
}

/** Time buckets for pending reminders, in the order people act on them. */
const BUCKETS = [
  { key: 'overdue', label: 'Overdue', test: (d: number) => d < 0, tone: 'text-danger-soft-fg' },
  { key: 'today', label: 'Today', test: (d: number) => d === 0, tone: 'text-warning-soft-fg' },
  { key: 'week', label: 'Next 7 days', test: (d: number) => d >= 1 && d <= 7, tone: 'text-fg' },
  { key: 'later', label: 'Later', test: (d: number) => d > 7, tone: 'text-fg' },
] as const

export function ReminderList({ rows, ...h }: { rows: ReminderRow[] } & ReminderHandlers) {
  const pending = rows.filter((r) => r.status !== 'completed').sort((a, b) => a.dueDate.localeCompare(b.dueDate))
  const completed = rows.filter((r) => r.status === 'completed').sort((a, b) => b.dueDate.localeCompare(a.dueDate))
  const groups = [
    ...BUCKETS.map((b) => ({ key: b.key, label: b.label, tone: b.tone, items: pending.filter((r) => b.test(daysUntil(r.dueDate))) })),
    { key: 'done', label: 'Completed', tone: 'text-fg-muted', items: completed },
  ].filter((g) => g.items.length > 0)

  return (
    <div className="space-y-5">
      {groups.map((g) => (
        <section key={g.key} aria-labelledby={`grp-${g.key}`}>
          <h2 id={`grp-${g.key}`} className={cn('mb-2 flex items-center gap-2 px-1 text-xs font-semibold tracking-wider uppercase', g.tone)}>
            {g.label} <span className="rounded-full bg-surface-muted px-1.5 text-[11px] font-medium text-fg-muted">{g.items.length}</span>
          </h2>
          <ul className="divide-y divide-border rounded-2xl border border-border bg-surface shadow-card">
            <AnimatePresence initial={false}>
              {g.items.map((r) => (
                <ReminderItem key={r.id} r={r} {...h} />
              ))}
            </AnimatePresence>
          </ul>
        </section>
      ))}
    </div>
  )
}
