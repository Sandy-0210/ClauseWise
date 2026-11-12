import { Suspense, useEffect, useState } from 'react'
import { Outlet, useLocation, useMatches } from 'react-router-dom'
import { motion } from 'framer-motion'
import { allNavItems } from '@/lib/navigation'
import { cn } from '@/lib/utils'
import { PageFallback } from './PageFallback'
import { Sidebar } from './Sidebar'
import { Topbar } from './Topbar'

const COLLAPSE_KEY = 'clausewise-sidebar-collapsed'

function readCollapsed() {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === '1'
  } catch {
    return false
  }
}

/**
 * The shell around every logged-in page: sidebar + top bar + page content.
 * <Outlet /> is where React Router renders the current page (Dashboard, Contracts, ...).
 */
export function AppLayout() {
  const [collapsed, setCollapsed] = useState(readCollapsed)
  const [mobileOpen, setMobileOpen] = useState(false)
  const location = useLocation()
  // Id of the deepest matched ROUTE (e.g. the assistant route), not the full URL.
  const routeId = useMatches().at(-1)?.id ?? location.pathname

  // Browser tab title follows the current page, e.g. "Risk Analysis · ClauseWise".
  // Only exact matches: detail pages like /contracts/101 set their own title (the contract's name).
  useEffect(() => {
    const page = allNavItems.find((item) => location.pathname === item.path)
    if (page) document.title = `${page.label} · ClauseWise`
  }, [location.pathname])

  // While the mobile drawer is open: Escape closes it, the page behind it cannot scroll,
  // and widening the window to desktop size (where the drawer is hidden) closes it too.
  useEffect(() => {
    if (!mobileOpen) return
    const close = () => setMobileOpen(false)
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && close()
    const desktop = window.matchMedia('(min-width: 64rem)') // Tailwind's `lg` breakpoint
    const onResize = () => desktop.matches && close()
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    document.addEventListener('keydown', onKey)
    desktop.addEventListener('change', onResize)
    return () => {
      document.body.style.overflow = previousOverflow
      document.removeEventListener('keydown', onKey)
      desktop.removeEventListener('change', onResize)
    }
  }, [mobileOpen])

  const toggleCollapsed = () => {
    setCollapsed((c) => {
      try {
        localStorage.setItem(COLLAPSE_KEY, c ? '0' : '1')
      } catch {
        /* ignore */
      }
      return !c
    })
  }

  return (
    <div className="min-h-dvh">
      <Sidebar collapsed={collapsed} onToggleCollapsed={toggleCollapsed} mobileOpen={mobileOpen} onCloseMobile={() => setMobileOpen(false)} />
      <div className={cn('flex min-h-dvh flex-col transition-[padding] duration-200 print:pl-0', collapsed ? 'lg:pl-[72px]' : 'lg:pl-64')}>
        <Topbar onOpenMobileNav={() => setMobileOpen(true)} />
        {/* A new key replays the fade-in — and REMOUNTS the page. Keying on the matched route (not the URL)
            means /contracts → /contracts/101 animates, but /assistant → /assistant/3 keeps the same
            AssistantPage alive. (Keying on the URL once destroyed the chat mid-answer.) */}
        <motion.main
          key={routeId}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.2, ease: 'easeOut' }}
          className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8 print:max-w-none print:p-0"
        >
          {/* Suspense: while a lazily-loaded page downloads, show the fallback — sidebar and top bar stay put. */}
          <Suspense fallback={<PageFallback />}>
            <Outlet />
          </Suspense>
        </motion.main>
      </div>
    </div>
  )
}
