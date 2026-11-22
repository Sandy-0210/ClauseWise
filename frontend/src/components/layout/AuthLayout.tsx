import { Suspense } from 'react'
import { Outlet } from 'react-router-dom'
import { FileSearch, Moon, ShieldCheck, Sparkles, Sun } from 'lucide-react'
import { Skeleton } from '@/components/ui'
import { useTheme } from '@/hooks/useTheme'
import { Logo } from './Logo'

const points = [
  { icon: Sparkles, title: 'Plain-English summaries', body: 'Every clause explained without the legal jargon.' },
  { icon: ShieldCheck, title: 'Risks flagged early', body: 'Auto-renewals, uncapped liability and other traps.' },
  { icon: FileSearch, title: 'Answers with page numbers', body: 'Ask questions and check the exact source.' },
]

/** Split screen for Login/Register: brand panel (desktop only) + the form. */
export function AuthLayout() {
  const { resolvedTheme, toggleTheme } = useTheme()
  return (
    <div className="grid min-h-dvh lg:grid-cols-2">
      {/* A fixed indigo in both themes (7.9): dark mode's lighter --primary (#818cf8) left the white text at 1.9–2.3:1 contrast. */}
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-[#4338ca] p-12 text-white lg:flex">
        {/* Soft decorative circles (purely visual, hidden from screen readers). */}
        <span className="pointer-events-none absolute -top-24 -right-24 size-80 rounded-full bg-white/10" aria-hidden />
        <span className="pointer-events-none absolute -bottom-32 -left-16 size-96 rounded-full bg-white/5" aria-hidden />
        <div className="relative flex items-center gap-2.5 text-lg font-semibold">
          <svg viewBox="0 0 32 32" className="size-8" aria-hidden>
            <rect width="32" height="32" rx="9" fill="#fff" />
            <path d="M11 8h7l5 5v11a2 2 0 0 1-2 2H11a2 2 0 0 1-2-2V10a2 2 0 0 1 2-2z" className="fill-primary" />
            <path d="M12.5 17.5l2.5 2.5 4.5-5" strokeWidth="2" fill="none" stroke="#fff" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          ClauseWise
        </div>
        <div className="relative max-w-md">
          <h2 className="text-3xl leading-tight font-semibold tracking-tight">Understand every clause. Make smarter decisions.</h2>
          <ul className="mt-10 space-y-6">
            {points.map(({ icon: Icon, title, body }) => (
              <li key={title} className="flex gap-4">
                <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-white/15">
                  <Icon className="size-5" aria-hidden />
                </span>
                <span>
                  <span className="block font-medium">{title}</span>
                  <span className="block text-sm text-white/85">{body}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-xs text-white/80">AI assistance only — not legal advice.</p>
      </aside>

      <main className="relative flex flex-col items-center justify-center px-4 py-10 sm:px-8">
        <button
          onClick={toggleTheme}
          aria-label={resolvedTheme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
          className="absolute top-4 right-4 flex size-9 cursor-pointer items-center justify-center rounded-lg text-fg-muted hover:bg-surface-muted hover:text-fg"
        >
          {resolvedTheme === 'dark' ? <Sun className="size-[18px]" /> : <Moon className="size-[18px]" />}
        </button>
        <div className="w-full max-w-sm">
          <Logo className="mb-8 lg:hidden" />
          {/* Login/Register are lazy-loaded, and this layout sits outside AppLayout's Suspense. */}
          <Suspense
            fallback={
              <div aria-busy="true" aria-label="Loading" className="space-y-3">
                <Skeleton className="h-8 w-40" />
                <Skeleton className="h-10" />
                <Skeleton className="h-10" />
                <Skeleton className="h-10" />
              </div>
            }
          >
            <Outlet />
          </Suspense>
        </div>
      </main>
    </div>
  )
}
