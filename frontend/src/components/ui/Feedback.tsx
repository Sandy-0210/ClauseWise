import type { ReactNode } from 'react'
import { AlertTriangle, RotateCw } from 'lucide-react'
import { cn, initials } from '@/lib/utils'
import { Button } from './Button'

/** Grey shimmering block shown while data loads. */
export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('animate-pulse rounded-lg bg-surface-muted', className)} aria-hidden />
}

/** Friendly message when a list has nothing to show. */
export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
}: {
  icon?: ReactNode
  title: string
  description?: string
  action?: ReactNode
  className?: string
}) {
  return (
    <div className={cn('flex flex-col items-center justify-center px-6 py-12 text-center', className)}>
      {icon && (
        <div className="mb-4 flex size-12 items-center justify-center rounded-2xl bg-primary-soft text-primary-soft-fg [&>svg]:size-6">
          {icon}
        </div>
      )}
      <h3 className="text-base font-semibold">{title}</h3>
      {description && <p className="mt-1 max-w-sm text-sm text-fg-muted">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

/**
 * Shown when data fails to load. role="alert" makes screen readers announce it,
 * and "Try again" re-runs the request — the user is never stuck on a spinner.
 */
export function LoadError({ title, message, onRetry, className }: { title: string; message?: string | null; onRetry: () => void; className?: string }) {
  return (
    <div role="alert" className={cn('rounded-2xl border border-border bg-surface shadow-card', className)}>
      <EmptyState
        icon={<AlertTriangle />}
        title={title}
        description={message ?? 'Something went wrong. Please try again.'}
        action={
          <Button variant="outline" leftIcon={<RotateCw className="size-4" />} onClick={onRetry}>
            Try again
          </Button>
        }
      />
    </div>
  )
}

/** Circle with the user's initials. */
export function Avatar({ name, className }: { name: string; className?: string }) {
  return (
    <span
      className={cn(
        'inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-linear-to-br from-primary to-violet-500 text-xs font-semibold text-white',
        className,
      )}
      aria-hidden
    >
      {initials(name)}
    </span>
  )
}

/** Title + subtitle + actions row at the top of every page. */
export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-sm text-fg-muted">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap gap-2">{actions}</div>}
    </div>
  )
}
