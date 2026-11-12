import { NavLink } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { ChevronsLeft, ChevronsRight, Info, X } from 'lucide-react'
import { useInAppAlerts } from '@/hooks/useNotifications'
import { useReminderBadge } from '@/hooks/useReminderBadge'
import { navGroups } from '@/lib/navigation'
import { preloadPage } from '@/lib/pageLoaders'
import { cn } from '@/lib/utils'
import { Logo } from './Logo'

interface SidebarProps {
  collapsed: boolean
  onToggleCollapsed: () => void
  mobileOpen: boolean
  onCloseMobile: () => void
}

/** The navigation list — shared by the desktop sidebar and the mobile drawer. */
function SidebarContent({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  // Live badge values per path (only Reminders has one today). Zero hides the badge.
  const reminderCount = useReminderBadge()
  const alertsOn = useInAppAlerts() // Settings → "In-app alerts" off hides the badge
  const badges: Record<string, number> = { '/reminders': alertsOn ? reminderCount : 0 }
  return (
    <nav aria-label="Main" className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
      {navGroups.map((group) => (
        <div key={group.label}>
          {!collapsed && (
            <p className="mb-1.5 px-3 text-[11px] font-semibold tracking-wider text-fg-subtle uppercase">{group.label}</p>
          )}
          <ul className="space-y-0.5">
            {group.items.map((item) => (
              <li key={item.path}>
                {/* NavLink knows whether its route is active, so we can highlight it. */}
                <NavLink
                  to={item.path}
                  onClick={onNavigate}
                  // Start downloading the page's code as soon as the user shows intent.
                  onMouseEnter={() => preloadPage(item.path)}
                  onFocus={() => preloadPage(item.path)}
                  title={collapsed ? item.label : undefined}
                  className={({ isActive }) =>
                    cn(
                      'group relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                      collapsed && 'justify-center px-0',
                      isActive ? 'bg-primary-soft text-primary-soft-fg' : 'text-fg-muted hover:bg-surface-muted hover:text-fg',
                    )
                  }
                >
                  <item.icon className="size-[18px] shrink-0" aria-hidden />
                  {!collapsed && <span className="flex-1 truncate">{item.label}</span>}
                  {(badges[item.path] ?? 0) > 0 &&
                    (collapsed ? (
                      <span className="absolute top-1.5 right-2 size-2 rounded-full bg-danger" aria-label={`${badges[item.path]} due soon`} />
                    ) : (
                      <span className="rounded-full bg-danger px-1.5 py-px text-[11px] font-semibold text-white" aria-label={`${badges[item.path]} due soon`}>
                        {badges[item.path]}
                      </span>
                    ))}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  )
}

function Disclaimer() {
  return (
    <div className="m-3 rounded-xl border border-border bg-surface-muted p-3 text-xs text-fg-muted">
      <div className="mb-1 flex items-center gap-1.5 font-medium text-fg">
        <Info className="size-3.5" aria-hidden /> AI assistance only
      </div>
      Insights are preliminary and not legal advice. Consult a lawyer for important decisions.
    </div>
  )
}

export function Sidebar({ collapsed, onToggleCollapsed, mobileOpen, onCloseMobile }: SidebarProps) {
  return (
    <>
      {/* Desktop: fixed column that can collapse to icons only. */}
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-30 hidden flex-col border-r border-border bg-surface transition-[width] duration-200 lg:flex print:hidden',
          collapsed ? 'w-[72px]' : 'w-64',
        )}
      >
        <div className={cn('flex h-16 items-center border-b border-border', collapsed ? 'justify-center' : 'px-5')}>
          <Logo collapsed={collapsed} />
        </div>
        <SidebarContent collapsed={collapsed} />
        {!collapsed && <Disclaimer />}
        <button
          onClick={onToggleCollapsed}
          className="flex h-11 cursor-pointer items-center justify-center gap-2 border-t border-border text-xs font-medium text-fg-muted hover:bg-surface-muted hover:text-fg"
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? <ChevronsRight className="size-4" /> : (<><ChevronsLeft className="size-4" /> Collapse</>)}
        </button>
      </aside>

      {/* Mobile / tablet: slide-in drawer with a dark backdrop. */}
      <AnimatePresence>
        {mobileOpen && (
          <div className="fixed inset-0 z-50 lg:hidden">
            <motion.div
              className="absolute inset-0 bg-black/40"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={onCloseMobile}
              aria-hidden
            />
            <motion.aside
              className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col bg-surface shadow-pop"
              initial={{ x: '-100%' }}
              animate={{ x: 0 }}
              exit={{ x: '-100%' }}
              transition={{ type: 'tween', duration: 0.22, ease: 'easeOut' }}
              aria-label="Navigation menu"
            >
              <div className="flex h-16 items-center justify-between border-b border-border px-5">
                <Logo />
                <button onClick={onCloseMobile} className="cursor-pointer rounded-lg p-1.5 text-fg-muted hover:bg-surface-muted" aria-label="Close menu">
                  <X className="size-5" />
                </button>
              </div>
              <SidebarContent collapsed={false} onNavigate={onCloseMobile} />
              <Disclaimer />
            </motion.aside>
          </div>
        )}
      </AnimatePresence>
    </>
  )
}
