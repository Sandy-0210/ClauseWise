import { useEffect, useRef, type KeyboardEvent } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from '@/components/ui'
import { addDays, daysUntil, isoDate, parseDate } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { ReminderRow } from '@/services/reminders'

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

interface Props {
  /** "YYYY-MM" */
  month: string
  /** "YYYY-MM-DD" */
  selectedDay: string | null
  rows: ReminderRow[]
  /**
   * ONE callback for month and/or day. Two separate URL updates in the same click overwrite each
   * other (the second one still sees the old URL), which once left "Today" stuck on the wrong month.
   */
  onNavigate: (change: { month?: string; day?: string }) => void
}

const shiftMonth = (month: string, delta: number) => {
  const [y, m] = month.split('-').map(Number) as [number, number]
  const d = new Date(y, m - 1 + delta, 1)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

/**
 * Month grid (weeks start on Monday).
 * Keyboard: the grid has ONE tab stop (the selected day); arrow keys move by day/week —
 * the standard "roving tabindex" pattern for date pickers, so keyboard users aren't forced to
 * Tab through 35 buttons.
 */
export function ReminderCalendar({ month, selectedDay, rows, onNavigate }: Props) {
  const gridRef = useRef<HTMLDivElement>(null)
  const focusAfterMove = useRef(false)

  const [y, m] = month.split('-').map(Number) as [number, number]
  const first = new Date(y, m - 1, 1)
  const offset = (first.getDay() + 6) % 7 // Monday = 0
  const daysInMonth = new Date(y, m, 0).getDate()
  const weeks = Math.ceil((offset + daysInMonth) / 7)
  const start = addDays(isoDate(first), -offset)
  const cells = Array.from({ length: weeks * 7 }, (_, i) => addDays(start, i))
  const today = isoDate()

  const byDay = new Map<string, ReminderRow[]>()
  for (const r of rows) byDay.set(r.dueDate, [...(byDay.get(r.dueDate) ?? []), r])

  // The one focusable cell: the selected day if it's in view, otherwise today / the 1st.
  const tabStop = selectedDay && cells.includes(selectedDay) ? selectedDay : cells.includes(today) ? today : isoDate(first)

  const move = (day: string) => {
    focusAfterMove.current = true
    onNavigate(day.slice(0, 7) !== month ? { month: day.slice(0, 7), day } : { day })
  }

  // After an arrow-key move, put keyboard focus on the newly selected cell.
  useEffect(() => {
    if (!focusAfterMove.current) return
    focusAfterMove.current = false
    gridRef.current?.querySelector<HTMLButtonElement>(`[data-day="${tabStop}"]`)?.focus()
  }, [tabStop])

  const onKeyDown = (e: KeyboardEvent) => {
    const steps: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }
    if (e.key in steps) {
      e.preventDefault()
      move(addDays(tabStop, steps[e.key]!))
    }
  }

  const monthLabel = first.toLocaleDateString('en-IN', { month: 'long', year: 'numeric' })

  return (
    <div className="rounded-2xl border border-border bg-surface shadow-card">
      <div className="flex items-center justify-between gap-2 border-b border-border px-4 py-3">
        <h2 className="text-base font-semibold" aria-live="polite">{monthLabel}</h2>
        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => onNavigate({ month: today.slice(0, 7), day: today })}
          >
            Today
          </Button>
          <Button variant="ghost" size="icon" onClick={() => onNavigate({ month: shiftMonth(month, -1) })} aria-label="Previous month">
            <ChevronLeft className="size-4" />
          </Button>
          <Button variant="ghost" size="icon" onClick={() => onNavigate({ month: shiftMonth(month, 1) })} aria-label="Next month">
            <ChevronRight className="size-4" />
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-7 border-b border-border text-center text-[11px] font-medium tracking-wide text-fg-subtle uppercase">
        {WEEKDAYS.map((d) => (
          <div key={d} className="py-2" aria-hidden>
            {d}
          </div>
        ))}
      </div>

      {/* ARIA grid structure: grid → row (one per week) → gridcell. Cells directly inside the grid
          (without rows) are invalid, and screen readers then can't announce row/column positions. */}
      <div ref={gridRef} role="grid" aria-label={`Reminders in ${monthLabel}`} onKeyDown={onKeyDown}>
        {Array.from({ length: weeks }, (_, w) => (
          <div key={w} role="row" className="grid grid-cols-7">
        {cells.slice(w * 7, w * 7 + 7).map((day, j) => {
          const i = w * 7 + j
          const items = byDay.get(day) ?? []
          const inMonth = day.slice(0, 7) === month
          const isToday = day === today
          const isSelected = day === selectedDay
          // Screen-reader-only context. The cell's spoken name = visible day number + this + visible chip titles,
          // so it always CONTAINS the visible text (WCAG 2.5.3) — an aria-label would replace it.
          const srContext = `, ${parseDate(day).toLocaleDateString('en-IN', { weekday: 'long', month: 'long' })}, ${items.length ? `${items.length} reminder${items.length > 1 ? 's' : ''}` : 'no reminders'}${items.length ? ':' : ''}`
          return (
            <button
              key={day}
              data-day={day}
              role="gridcell"
              aria-selected={isSelected}
              tabIndex={day === tabStop ? 0 : -1}
              onClick={() => onNavigate(day.slice(0, 7) !== month ? { month: day.slice(0, 7), day } : { day })}
              className={cn(
                'relative flex min-h-16 cursor-pointer flex-col items-stretch gap-1 border-border p-1.5 text-left transition-colors sm:min-h-24 sm:p-2',
                i % 7 !== 6 && 'border-r',
                i < cells.length - 7 && 'border-b',
                inMonth ? 'bg-surface hover:bg-surface-muted/60' : 'bg-surface-muted/40 text-fg-subtle',
                isSelected && 'bg-primary-soft/50 hover:bg-primary-soft/60',
              )}
            >
              <span
                className={cn(
                  'flex size-6 items-center justify-center rounded-full text-xs',
                  isToday ? 'bg-primary font-semibold text-primary-fg' : inMonth ? 'text-fg' : 'text-fg-subtle',
                )}
              >
                {parseDate(day).getDate()}
              </span>
              <span className="sr-only">{srContext}</span>
              {/* Phones: coloured dots. Wider screens: up to 2 title chips + "+n more". */}
              {items.length > 0 && (
                <>
                  <span className="flex flex-wrap gap-0.5 sm:hidden" aria-hidden>
                    {items.slice(0, 4).map((r) => (
                      <span key={r.id} className={cn('size-1.5 rounded-full', r.status === 'completed' ? 'bg-border-strong' : daysUntil(r.dueDate) < 0 ? 'bg-danger' : 'bg-primary')} />
                    ))}
                  </span>
                  <span className="hidden space-y-0.5 sm:block">
                    {items.slice(0, 2).map((r) => (
                      <span
                        key={r.id}
                        className={cn(
                          'block truncate rounded px-1.5 py-0.5 text-[11px] leading-tight',
                          r.status === 'completed'
                            ? 'bg-surface-muted text-fg-subtle line-through'
                            : daysUntil(r.dueDate) < 0
                              ? 'bg-danger-soft text-danger-soft-fg'
                              : 'bg-primary-soft text-primary-soft-fg',
                        )}
                      >
                        {r.title}
                      </span>
                    ))}
                    {items.length > 2 && <span className="block px-1.5 text-[11px] text-fg-muted">+{items.length - 2} more</span>}
                  </span>
                </>
              )}
            </button>
          )
        })}
          </div>
        ))}
      </div>
    </div>
  )
}
