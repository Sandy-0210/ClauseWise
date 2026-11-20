import { Bell, Bot, FileCheck2, FileUp, FileBarChart, ShieldAlert } from 'lucide-react'
import { Link } from 'react-router-dom'
import { formatRelativeTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { Activity, ActivityAction } from '@/types'

const actionMeta: Record<ActivityAction, { icon: typeof Bell; style: string }> = {
  uploaded: { icon: FileUp, style: 'bg-info-soft text-info-soft-fg' },
  analyzed: { icon: FileCheck2, style: 'bg-success-soft text-success-soft-fg' },
  risk_found: { icon: ShieldAlert, style: 'bg-danger-soft text-danger-soft-fg' },
  reminder_created: { icon: Bell, style: 'bg-warning-soft text-warning-soft-fg' },
  chat: { icon: Bot, style: 'bg-primary-soft text-primary-soft-fg' },
  report_generated: { icon: FileBarChart, style: 'bg-surface-muted text-fg-muted' },
}

/** Vertical timeline of recent events (the `activity_logs` table, via GET /dashboard). */
export function RecentActivity({ items }: { items: Activity[] }) {
  return (
    <ol className="relative space-y-4">
      {/* The thin vertical line behind the icons. */}
      <span className="absolute top-2 bottom-2 left-4 w-px bg-border" aria-hidden />
      {items.map((a) => {
        const { icon: Icon, style } = actionMeta[a.action]
        const body = (
          <>
            <p className="text-sm text-fg">{a.message}</p>
            <p className="mt-0.5 text-xs text-fg-subtle">{formatRelativeTime(a.createdAt)}</p>
          </>
        )
        return (
          <li key={a.id} className="relative flex gap-3">
            <span className={cn('relative z-10 flex size-8 shrink-0 items-center justify-center rounded-full ring-4 ring-surface', style)}>
              <Icon className="size-4" aria-hidden />
            </span>
            {a.contractId ? (
              <Link to={`/contracts/${a.contractId}`} className="min-w-0 rounded-lg hover:[&>p:first-child]:text-primary">
                {body}
              </Link>
            ) : (
              <div className="min-w-0">{body}</div>
            )}
          </li>
        )
      })}
    </ol>
  )
}
