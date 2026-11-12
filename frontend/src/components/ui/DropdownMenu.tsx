import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { cn } from '@/lib/utils'

export type MenuItem =
  | { label: string; icon?: ReactNode; onSelect: () => void; danger?: boolean; disabled?: boolean }
  | 'separator'

interface DropdownMenuProps {
  /** Render the button that opens the menu. Spread `props` onto it. */
  trigger: (props: {
    ref: React.Ref<HTMLButtonElement>
    onClick: () => void
    'aria-haspopup': 'menu'
    'aria-expanded': boolean
    'aria-controls': string
  }) => ReactNode
  items: MenuItem[]
  /** Menu width in px. */
  width?: number
}

const MENU_GAP = 4

/**
 * Accessible action menu (the "⋯" button on table rows).
 *
 * Why a portal? Tables sit inside `overflow-x-auto` containers, which would clip a menu
 * drawn inside them. createPortal renders the menu into <body> instead, and we position it
 * with `position: fixed` next to the button. If there's no room below, it opens upward.
 *
 * Keyboard: Enter/Space opens, ↑/↓ move, Escape closes and returns focus to the button.
 */
export function DropdownMenu({ trigger, items, width = 232 }: DropdownMenuProps) {
  const [open, setOpen] = useState(false)
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const menuRef = useRef<HTMLDivElement>(null)
  const menuId = useId()

  const close = useCallback((returnFocus = true) => {
    setOpen(false)
    if (returnFocus) triggerRef.current?.focus()
  }, [])

  // Measure where to draw the menu (runs before the browser paints, so no flicker).
  useLayoutEffect(() => {
    if (!open || !triggerRef.current || !menuRef.current) return
    const t = triggerRef.current.getBoundingClientRect()
    const h = menuRef.current.offsetHeight
    const below = t.bottom + MENU_GAP + h <= window.innerHeight - 8
    setPos({
      top: below ? t.bottom + MENU_GAP : t.top - MENU_GAP - h,
      left: Math.min(Math.max(8, t.right - width), window.innerWidth - width - 8),
    })
    menuRef.current.querySelector<HTMLButtonElement>('[role=menuitem]:not(:disabled)')?.focus()
  }, [open, width])

  useEffect(() => {
    if (!open) return
    const onPointer = (e: PointerEvent) => {
      const target = e.target as Node
      if (!menuRef.current?.contains(target) && !triggerRef.current?.contains(target)) close(false)
    }
    const onScrollOrResize = () => close(false) // a fixed menu would drift away from its button
    document.addEventListener('pointerdown', onPointer)
    window.addEventListener('resize', onScrollOrResize)
    window.addEventListener('scroll', onScrollOrResize, true)
    return () => {
      document.removeEventListener('pointerdown', onPointer)
      window.removeEventListener('resize', onScrollOrResize)
      window.removeEventListener('scroll', onScrollOrResize, true)
    }
  }, [open, close])

  const onMenuKeyDown = (e: React.KeyboardEvent) => {
    const buttons = [...(menuRef.current?.querySelectorAll<HTMLButtonElement>('[role=menuitem]:not(:disabled)') ?? [])]
    const index = buttons.indexOf(document.activeElement as HTMLButtonElement)
    if (e.key === 'Escape' || e.key === 'Tab') {
      e.preventDefault()
      close()
    } else if (e.key === 'ArrowDown') {
      e.preventDefault()
      buttons[(index + 1) % buttons.length]?.focus()
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      buttons[(index - 1 + buttons.length) % buttons.length]?.focus()
    }
  }

  return (
    <>
      {trigger({
        ref: triggerRef,
        onClick: () => (open ? close(false) : (setPos(null), setOpen(true))),
        'aria-haspopup': 'menu',
        'aria-expanded': open,
        'aria-controls': menuId,
      })}
      {createPortal(
        <AnimatePresence>
          {open && (
            <motion.div
              ref={menuRef}
              id={menuId}
              role="menu"
              onKeyDown={onMenuKeyDown}
              initial={{ opacity: 0, scale: 0.97 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.97 }}
              transition={{ duration: 0.12 }}
              style={{ position: 'fixed', width, top: pos?.top ?? -9999, left: pos?.left ?? -9999 }}
              className="z-50 rounded-xl border border-border bg-surface p-1 shadow-pop"
            >
              {items.map((item, i) =>
                item === 'separator' ? (
                  <div key={`sep-${i}`} className="my-1 h-px bg-border" role="separator" />
                ) : (
                  <button
                    key={item.label}
                    role="menuitem"
                    disabled={item.disabled}
                    onClick={() => {
                      close()
                      item.onSelect()
                    }}
                    className={cn(
                      'flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm outline-none disabled:cursor-not-allowed disabled:opacity-50 [&>svg]:size-4',
                      item.danger
                        ? 'text-danger-soft-fg hover:bg-danger-soft focus-visible:bg-danger-soft'
                        : 'text-fg-muted hover:bg-surface-muted hover:text-fg focus-visible:bg-surface-muted focus-visible:text-fg',
                    )}
                  >
                    {item.icon}
                    {item.label}
                  </button>
                ),
              )}
            </motion.div>
          )}
        </AnimatePresence>,
        document.body,
      )}
    </>
  )
}
