import { isRouteErrorResponse, Link, useRouteError } from 'react-router-dom'
import { RefreshCw, TriangleAlert } from 'lucide-react'
import { Button } from '@/components/ui'

/**
 * React Router shows this instead of a blank screen when a page crashes while rendering or its
 * code chunk fails to download.
 *
 * The chunk case matters after every deployment: file names contain a content hash
 * (DashboardPage-a1b2c3.js), so a tab opened BEFORE the deploy may ask for a file that no longer
 * exists. Reloading fetches the new index.html with the new file names.
 */
export function RouteError() {
  const error = useRouteError()
  const chunkFailed =
    error instanceof Error && /Failed to fetch dynamically imported module|Importing a module script failed|error loading dynamically imported module/i.test(error.message)

  const message = chunkFailed
    ? 'A newer version of ClauseWise is available, or your connection dropped while loading this page.'
    : isRouteErrorResponse(error)
      ? `${error.status} ${error.statusText}`
      : 'Something went wrong while showing this page. Your data is safe.'

  return (
    <div role="alert" className="flex min-h-[60vh] flex-col items-center justify-center px-4 text-center">
      <span className="mb-4 flex size-12 items-center justify-center rounded-2xl bg-danger-soft text-danger-soft-fg">
        <TriangleAlert className="size-6" aria-hidden />
      </span>
      <h1 className="text-xl font-semibold">{chunkFailed ? "This page couldn't load" : 'Something went wrong'}</h1>
      <p className="mt-2 max-w-md text-sm text-fg-muted">{message}</p>
      <div className="mt-6 flex gap-2">
        <Button leftIcon={<RefreshCw className="size-4" />} onClick={() => window.location.reload()}>
          Reload page
        </Button>
        <Link to="/dashboard">
          <Button variant="outline">Go to dashboard</Button>
        </Link>
      </div>
      {import.meta.env.DEV && error instanceof Error && (
        // Only in development: the technical message, to help debugging.
        <pre className="mt-6 max-w-xl overflow-x-auto rounded-lg bg-surface-muted p-3 text-left text-xs text-fg-muted">{error.message}</pre>
      )}
    </div>
  )
}
