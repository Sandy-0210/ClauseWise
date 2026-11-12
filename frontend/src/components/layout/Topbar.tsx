import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { Bell, LogOut, Menu, Monitor, Moon, Search, Settings, Sun, User as UserIcon } from 'lucide-react'
import toast from 'react-hot-toast'
import { Avatar } from '@/components/ui'
import { useClickOutside } from '@/hooks/useClickOutside'
import { useTheme } from '@/hooks/useTheme'
import { useCurrentUser } from '@/hooks/useCurrentUser'
import { logout } from '@/services/auth'
import { mockNotifications } from '@/mocks/user'
import { cn } from '@/lib/utils'

const dropdownMotion = {
  initial: { opacity: 0, y: -6, scale: 0.98 },
  animate: { opacity: 1, y: 0, scale: 1 },
  exit: { opacity: 0, y: -6, scale: 0.98 },
  transition: { duration: 0.14 },
}

const themeOptions = [
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'dark', label: 'Dark', icon: Moon },
  { value: 'system', label: 'System', icon: Monitor },
] as const

function IconButton({ label, onClick, children, active }: { label: string; onClick: () => void; children: React.ReactNode; active?: boolean }) {
  return (
    <button
      onClick={onClick}
      aria-label={label}
      title={label}
      className={cn(
        'relative inline-flex size-9 cursor-pointer items-center justify-center rounded-lg text-fg-muted transition-colors hover:bg-surface-muted hover:text-fg',
        active && 'bg-surface-muted text-fg',
      )}
    >
      {children}
    </button>
  )
}

export function Topbar({ onOpenMobileNav }: { onOpenMobileNav: () => void }) {
  const user = useCurrentUser()
  const navigate = useNavigate()
  const { theme, setTheme, resolvedTheme, toggleTheme } = useTheme()
  const [query, setQuery] = useState('')
  const [menu, setMenu] = useState<'notifications' | 'user' | null>(null)
  const [notifications, setNotifications] = useState(mockNotifications)
  const searchRef = useRef<HTMLInputElement>(null)
  const menusRef = useRef<HTMLDivElement>(null)

  const closeMenu = useCallback(() => setMenu(null), [])
  useClickOutside(menusRef, closeMenu, menu !== null)

  // Keyboard shortcut: ⌘K / Ctrl+K focuses search.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        searchRef.current?.focus()
      }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])

  const onSearch = (e: FormEvent) => {
    e.preventDefault()
    const q = query.trim()
    if (!q) return
    navigate(`/contracts?q=${encodeURIComponent(q)}`)
    searchRef.current?.blur()
  }

  const unread = notifications.filter((n) => n.unread).length

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-border bg-surface/80 px-4 backdrop-blur-md sm:px-6 print:hidden">
      <div className="lg:hidden">
        <IconButton label="Open menu" onClick={onOpenMobileNav}>
          <Menu className="size-5" />
        </IconButton>
      </div>

      <form onSubmit={onSearch} role="search" className="relative max-w-md flex-1">
        <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-subtle" aria-hidden />
        <input
          ref={searchRef}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search contracts…"
          aria-label="Search contracts"
          className="h-9 w-full rounded-lg border border-border bg-surface-muted pr-3 pl-9 sm:pr-12 text-sm placeholder:text-fg-subtle focus:border-primary focus:bg-surface focus:ring-4 focus:ring-primary/15 focus:outline-none"
        />
        <kbd className="pointer-events-none absolute top-1/2 right-2 hidden -translate-y-1/2 rounded border border-border bg-surface px-1.5 font-mono text-[10px] text-fg-subtle sm:block">
          ⌘K
        </kbd>
      </form>

      <div ref={menusRef} className="ml-auto flex items-center gap-1">
        <IconButton label={resolvedTheme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'} onClick={toggleTheme}>
          {resolvedTheme === 'dark' ? <Sun className="size-[18px]" /> : <Moon className="size-[18px]" />}
        </IconButton>

        {/* Notifications */}
        <div className="relative">
          <IconButton label="Notifications" active={menu === 'notifications'} onClick={() => setMenu(menu === 'notifications' ? null : 'notifications')}>
            <Bell className="size-[18px]" />
            {unread > 0 && <span className="absolute top-2 right-2 size-2 rounded-full bg-danger ring-2 ring-surface" />}
          </IconButton>
          <AnimatePresence>
            {menu === 'notifications' && (
              <motion.div {...dropdownMotion} className="absolute right-0 mt-2 w-80 max-w-[calc(100vw-2rem)] origin-top-right rounded-xl border border-border bg-surface shadow-pop">
                <div className="flex items-center justify-between border-b border-border px-4 py-3">
                  <p className="font-semibold">Notifications</p>
                  <button
                    className="cursor-pointer text-xs font-medium text-primary hover:underline disabled:cursor-default disabled:text-fg-subtle disabled:no-underline"
                    disabled={unread === 0}
                    onClick={() => setNotifications((list) => list.map((n) => ({ ...n, unread: false })))}
                  >
                    Mark all read
                  </button>
                </div>
                <ul className="max-h-80 overflow-y-auto py-1">
                  {notifications.map((n) => (
                    <li key={n.id} className="flex gap-3 px-4 py-2.5 hover:bg-surface-muted">
                      <span className={cn('mt-1.5 size-2 shrink-0 rounded-full', n.unread ? 'bg-primary' : 'bg-transparent')} />
                      <div className="min-w-0">
                        <p className={cn('text-sm', n.unread ? 'font-medium text-fg' : 'text-fg-muted')}>{n.title}</p>
                        <p className="text-xs text-fg-subtle">{n.time}</p>
                      </div>
                    </li>
                  ))}
                </ul>
                <Link to="/reminders" onClick={closeMenu} className="block border-t border-border px-4 py-2.5 text-center text-sm font-medium text-primary hover:bg-surface-muted">
                  View all reminders
                </Link>
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        {/* User menu */}
        <div className="relative ml-1">
          <button
            onClick={() => setMenu(menu === 'user' ? null : 'user')}
            className="flex cursor-pointer items-center gap-2 rounded-lg p-1 hover:bg-surface-muted"
            aria-label="Account menu"
            aria-expanded={menu === 'user'}
          >
            <Avatar name={user.fullName} />
            <span className="hidden text-left md:block">
              <span className="block text-sm leading-tight font-medium">{user.fullName}</span>
              <span className="block text-xs leading-tight text-fg-subtle">{user.organization}</span>
            </span>
          </button>
          <AnimatePresence>
            {menu === 'user' && (
              <motion.div {...dropdownMotion} className="absolute right-0 mt-2 w-60 origin-top-right rounded-xl border border-border bg-surface p-1 shadow-pop">
                <div className="px-3 py-2.5">
                  <p className="text-sm font-medium">{user.fullName}</p>
                  <p className="truncate text-xs text-fg-subtle">{user.email}</p>
                </div>
                <div className="my-1 h-px bg-border" />
                <Link to="/settings" onClick={closeMenu} className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-fg-muted hover:bg-surface-muted hover:text-fg">
                  <UserIcon className="size-4" /> Profile
                </Link>
                <Link to="/settings" onClick={closeMenu} className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-fg-muted hover:bg-surface-muted hover:text-fg">
                  <Settings className="size-4" /> Settings
                </Link>
                <div className="my-1 h-px bg-border" />
                {/* Three-way theme choice. "System" follows the operating system's light/dark setting. */}
                <div className="px-3 py-2">
                  <p className="mb-1.5 text-xs font-medium text-fg-subtle">Theme</p>
                  <div role="radiogroup" aria-label="Theme" className="grid grid-cols-3 gap-1 rounded-lg bg-surface-muted p-1">
                    {themeOptions.map(({ value, label, icon: Icon }) => (
                      <button
                        key={value}
                        role="radio"
                        aria-checked={theme === value}
                        onClick={() => setTheme(value)}
                        className={cn(
                          'flex cursor-pointer items-center justify-center gap-1 rounded-md py-1 text-xs font-medium transition-colors',
                          theme === value ? 'bg-surface text-fg shadow-card' : 'text-fg-muted hover:text-fg',
                        )}
                      >
                        <Icon className="size-3.5" aria-hidden /> {label}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="my-1 h-px bg-border" />
                <button
                  onClick={() => {
                    closeMenu()
                    logout('user') // RequireAuth then redirects to a fresh /login (Phase 7: also POST /auth/logout)
                    toast.success('Signed out')
                  }}
                  className="flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-danger hover:bg-danger-soft"
                >
                  <LogOut className="size-4" /> Sign out
                </button>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </header>
  )
}
