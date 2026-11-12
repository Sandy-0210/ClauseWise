import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import { FileQuestion } from 'lucide-react'
import { Button } from '@/components/ui'
import { Logo } from '@/components/layout/Logo'

export function NotFoundPage() {
  // This page sits outside the app layout, so it sets its own tab title (it used to keep the previous page's).
  useEffect(() => {
    document.title = 'Page not found · ClauseWise'
  }, [])
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center px-4 text-center">
      <Logo className="mb-10" />
      <div className="mb-5 flex size-14 items-center justify-center rounded-2xl bg-primary-soft text-primary-soft-fg">
        <FileQuestion className="size-7" />
      </div>
      <p className="font-mono text-sm text-fg-subtle">404</p>
      <h1 className="mt-1 text-2xl font-semibold tracking-tight">This page isn't in any contract</h1>
      <p className="mt-2 max-w-sm text-fg-muted">The page you're looking for doesn't exist or was moved.</p>
      <Link to="/dashboard" className="mt-6">
        <Button>Back to dashboard</Button>
      </Link>
    </div>
  )
}
