import { cn } from '@/lib/utils'

/** ClauseWise mark (document + check) and wordmark. */
export function Logo({ collapsed = false, className }: { collapsed?: boolean; className?: string }) {
  return (
    <div className={cn('flex items-center gap-2.5', className)}>
      <svg viewBox="0 0 32 32" className="size-8 shrink-0" aria-hidden>
        <rect width="32" height="32" rx="9" className="fill-primary" />
        <path d="M11 8h7l5 5v11a2 2 0 0 1-2 2H11a2 2 0 0 1-2-2V10a2 2 0 0 1 2-2z" fill="#fff" />
        <path d="M12.5 17.5l2.5 2.5 4.5-5" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round" className="stroke-primary" />
      </svg>
      {!collapsed && (
        <span className="text-[17px] font-semibold tracking-tight">
          Clause<span className="text-primary">Wise</span>
        </span>
      )}
    </div>
  )
}
