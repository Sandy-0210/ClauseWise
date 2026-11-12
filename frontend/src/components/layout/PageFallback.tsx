import { Skeleton } from '@/components/ui'

/**
 * Shown by <Suspense> while a page's code chunk downloads (usually a few milliseconds on a
 * second visit, a little longer on slow connections). Shaped like a typical page so nothing jumps.
 */
export function PageFallback() {
  return (
    <div aria-busy="true" aria-label="Loading page">
      {/* Thin indeterminate bar at the very top of the content area. */}
      <div className="fixed inset-x-0 top-0 z-50 h-0.5 overflow-hidden">
        <div className="h-full w-1/3 animate-[page-load_1s_ease-in-out_infinite] bg-primary" />
      </div>
      <Skeleton className="h-8 w-56" />
      <Skeleton className="mt-2 h-4 w-80 max-w-full" />
      <div className="mt-8 grid grid-cols-2 gap-4 xl:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-28 rounded-2xl" />
        ))}
      </div>
      <Skeleton className="mt-4 h-72 rounded-2xl" />
    </div>
  )
}
