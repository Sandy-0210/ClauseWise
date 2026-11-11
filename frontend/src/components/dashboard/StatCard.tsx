import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight } from 'lucide-react'
import { cn } from '@/lib/utils'

type Tone = 'primary' | 'warning' | 'danger' | 'success'

const toneStyles: Record<Tone, string> = {
  primary: 'bg-primary-soft text-primary-soft-fg',
  warning: 'bg-warning-soft text-warning-soft-fg',
  danger: 'bg-danger-soft text-danger-soft-fg',
  success: 'bg-success-soft text-success-soft-fg',
}

interface StatCardProps {
  label: string
  value: ReactNode
  /** One short line of context under the number. */
  detail: ReactNode
  icon: ReactNode
  tone?: Tone
  /** Clicking the card opens the related, pre-filtered page. */
  to: string
}

/** KPI tile: label, big number, one line of context. The whole card is a link. */
export function StatCard({ label, value, detail, icon, tone = 'primary', to }: StatCardProps) {
  return (
    <Link
      to={to}
      className="group relative flex flex-col gap-2 rounded-2xl border border-border bg-surface p-4 shadow-card transition-colors hover:border-border-strong sm:gap-3 sm:p-5"
    >
      <div className="flex items-start justify-between gap-2">
        <span className="text-sm font-medium text-fg-muted">{label}</span>
        <span className={cn('flex size-8 shrink-0 items-center justify-center rounded-lg [&>svg]:size-4', toneStyles[tone])}>{icon}</span>
      </div>
      <div className="text-2xl font-semibold tracking-tight text-fg sm:text-3xl">{value}</div>
      <div className="flex items-center justify-between gap-2 text-xs text-fg-muted">
        <span>{detail}</span>
        <ArrowUpRight className="size-4 shrink-0 text-fg-subtle opacity-0 transition-opacity group-hover:opacity-100" aria-hidden />
      </div>
    </Link>
  )
}
