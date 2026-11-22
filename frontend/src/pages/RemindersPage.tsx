import { useCallback, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { BellOff, CalendarDays, CalendarPlus, List, Plus, Search } from 'lucide-react'
import { Button, Card, EmptyState, Input, LoadError, PageHeader, Select, Skeleton, Tabs } from '@/components/ui'
import { ReminderCalendar } from '@/components/reminders/ReminderCalendar'
import { ReminderFormModal } from '@/components/reminders/ReminderFormModal'
import { ReminderList } from '@/components/reminders/ReminderList'
import { errorMessage, useAsync } from '@/hooks/useAsync'
import { useDataVersion } from '@/hooks/useDataVersion'
import { daysUntil, formatDate, isoDate } from '@/lib/format'
import { reminderTypeLabels } from '@/lib/labels'
import { cn } from '@/lib/utils'
import {
  completeReminder,
  createReminder,
  deleteReminder,
  listReminderContracts,
  listReminders,
  reopenReminder,
  restoreReminder,
  snoozeReminder,
  updateReminder,
  type ReminderInput,
  type ReminderRow,
} from '@/services/reminders'
import type { ReminderType } from '@/types'

type Tab = 'active' | 'overdue' | 'completed' | 'all'
const TABS: { value: Tab; label: string }[] = [
  { value: 'active', label: 'To do' },
  { value: 'overdue', label: 'Overdue' },
  { value: 'completed', label: 'Completed' },
  { value: 'all', label: 'All' },
]

const matchesTab = (r: ReminderRow, tab: Tab) =>
  tab === 'all' || (tab === 'completed' ? r.status === 'completed' : r.status !== 'completed' && (tab === 'active' || daysUntil(r.dueDate) < 0))

export function RemindersPage() {
  const [params, setParams] = useSearchParams()
  const view = params.get('view') === 'calendar' ? 'calendar' : 'list'
  const tab = (TABS.find((t) => t.value === params.get('tab'))?.value ?? 'active') as Tab
  const type = (params.get('type') ?? 'all') as ReminderType | 'all'
  const q = (params.get('q') ?? '').trim().toLowerCase()
  const month = /^\d{4}-\d{2}$/.test(params.get('month') ?? '') ? params.get('month')! : isoDate().slice(0, 7)
  const day = /^\d{4}-\d{2}-\d{2}$/.test(params.get('day') ?? '') ? params.get('day')! : null

  const setParam = useCallback(
    (changes: Record<string, string | null>, replace = false) =>
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev)
          for (const [k, v] of Object.entries(changes)) {
            if (v === null || v === '') next.delete(k)
            else next.set(k, v)
          }
          return next
        },
        { replace },
      ),
    [setParams],
  )

  // Reload when reminders change anywhere (the dashboard, a contract page, an upload's analysis).
  const changes = useDataVersion(['reminders'])
  const { data: rows, setData: setRows, error, retry: reload } = useAsync(listReminders, [changes])
  const contracts = useAsync(listReminderContracts).data ?? []
  const [form, setForm] = useState<{ mode: 'create' | 'edit'; id?: number; initial: ReminderInput; key: number } | null>(null)


  // ---------- filtering ----------
  const all = rows ?? []
  const filtered = all.filter((r) => (type === 'all' || r.reminderType === type) && (!q || `${r.title} ${r.contractTitle ?? ''}`.toLowerCase().includes(q)))
  const counts = Object.fromEntries(TABS.map((t) => [t.value, filtered.filter((r) => matchesTab(r, t.value)).length])) as Record<Tab, number>
  const pending = all.filter((r) => r.status !== 'completed')
  const summary = {
    overdue: pending.filter((r) => daysUntil(r.dueDate) < 0).length,
    week: pending.filter((r) => daysUntil(r.dueDate) >= 0 && daysUntil(r.dueDate) <= 7).length,
    later: pending.filter((r) => daysUntil(r.dueDate) > 7).length,
  }

  // ---------- actions (each shows a toast; destructive ones offer Undo instead of a confirm dialog) ----------
  const undoToast = (message: string, undo: () => Promise<void>) =>
    toast(
      (t) => (
        <span className="flex items-center gap-3">
          {message}
          <button
            className="cursor-pointer font-semibold text-primary hover:underline"
            onClick={() => {
              toast.dismiss(t.id)
              void safely(undo)
            }}
          >
            Undo
          </button>
        </span>
      ),
      { duration: 5000 },
    )

  /**
   * Runs a change, then reloads to pick up server-side changes.
   * If it fails: show why and put the list back exactly as it was before the optimistic update.
   * (We restore a snapshot instead of only reloading — during an outage the reload would fail too,
   * leaving the wrong state on screen.)
   */
  const safely = async (action: () => Promise<unknown>, snapshot?: ReminderRow[] | null) => {
    try {
      await action()
    } catch (e) {
      if (snapshot !== undefined) setRows(snapshot)
      toast.error(errorMessage(e))
    }
    reload()
  }

  const handlers = {
    onToggleComplete: (r: ReminderRow) => {
      const done = r.status !== 'completed'
      const before = rows
      setRows((rs) => rs && rs.map((x) => (x.id === r.id ? { ...x, status: done ? 'completed' : 'pending' } : x))) // optimistic
      return safely(async () => {
        if (done) {
          await completeReminder(r.id)
          undoToast('Marked as done', () => reopenReminder(r.id))
        } else {
          await reopenReminder(r.id)
          toast.success('Moved back to To do')
        }
      }, before)
    },
    onSnooze: (r: ReminderRow, days: number) =>
      safely(async () => {
        const newDate = await snoozeReminder(r.id, days)
        undoToast(`Snoozed to ${formatDate(newDate)}`, () => updateReminder(r.id, { dueDate: r.dueDate }))
      }),
    onEdit: (r: ReminderRow) =>
      setForm({ mode: 'edit', id: r.id, key: Date.now(), initial: { title: r.title, dueDate: r.dueDate, reminderType: r.reminderType, priority: r.priority, contractId: r.contractId } }),
    onDelete: (r: ReminderRow) => {
      const before = rows
      setRows((rs) => rs && rs.filter((x) => x.id !== r.id)) // optimistic
      return safely(async () => {
        await deleteReminder(r.id)
        undoToast('Reminder deleted', () => restoreReminder(r.id))
      }, before)
    },
  }

  const openCreate = (dueDate = '') =>
    setForm({ mode: 'create', key: Date.now(), initial: { title: '', dueDate, reminderType: 'custom', priority: 'medium', contractId: null } })

  const submitForm = async (input: ReminderInput) => {
    if (!form) return
    try {
      if (form.mode === 'create') {
        await createReminder(input)
        toast.success('Reminder created')
      } else if (form.id) {
        await updateReminder(form.id, input)
        toast.success('Reminder updated')
      }
    } catch (e) {
      toast.error(errorMessage(e)) // the form stays open with the user's input, ready to retry
      return
    }
    setForm(null)
    reload()
  }

  // ---------- render ----------
  const dayRows = day ? filtered.filter((r) => r.dueDate === day) : []
  const canAddOnDay = day !== null && day >= isoDate()

  return (
    <>
      <PageHeader
        title="Reminders"
        description="Deadlines, renewal notices, and payments — so nothing slips through."
        actions={
          <>
            <div role="radiogroup" aria-label="View" className="flex rounded-lg border border-border bg-surface p-0.5">
              {(
                [
                  ['list', 'List', List],
                  ['calendar', 'Calendar', CalendarDays],
                ] as const
              ).map(([v, label, Icon]) => (
                <button
                  key={v}
                  role="radio"
                  aria-checked={view === v}
                  onClick={() => setParam({ view: v === 'list' ? null : v })}
                  className={cn('flex cursor-pointer items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition-colors', view === v ? 'bg-primary-soft text-primary-soft-fg' : 'text-fg-muted hover:text-fg')}
                >
                  <Icon className="size-4" aria-hidden /> {label}
                </button>
              ))}
            </div>
            <Button leftIcon={<Plus className="size-4" />} onClick={() => openCreate()}>
              New reminder
            </Button>
          </>
        }
      />

      {rows === null && error ? (
        <LoadError title="Couldn't load reminders" message={error} onRetry={reload} />
      ) : rows === null ? (
        <div aria-busy="true" aria-label="Loading reminders" className="space-y-3">
          <div className="grid grid-cols-3 gap-3">
            {[0, 1, 2].map((i) => <Skeleton key={i} className="h-20 rounded-2xl" />)}
          </div>
          <Skeleton className="h-96 rounded-2xl" />
        </div>
      ) : (
        <>
          {/* At-a-glance numbers (pending only). */}
          <div className="mb-5 grid grid-cols-3 gap-3 sm:gap-4">
            {(
              [
                ['Overdue', summary.overdue, summary.overdue ? 'text-danger-soft-fg' : 'text-fg'],
                ['Next 7 days', summary.week, 'text-fg'],
                ['Later', summary.later, 'text-fg'],
              ] as const
            ).map(([label, n, tone]) => (
              <div key={label} className="rounded-2xl border border-border bg-surface p-3 shadow-card sm:p-4">
                <p className="text-xs text-fg-muted sm:text-sm">{label}</p>
                <p className={cn('mt-1 text-2xl font-semibold tracking-tight', tone)}>{n}</p>
              </div>
            ))}
          </div>

          <div className="mb-4 flex flex-col gap-3 sm:flex-row">
            <div className="flex-1 sm:max-w-sm">
              <Input
                defaultValue={params.get('q') ?? ''}
                onChange={(e) => setParam({ q: e.target.value }, true)}
                placeholder="Search reminders or contracts…"
                aria-label="Search reminders"
                leftIcon={<Search />}
              />
            </div>
            <div className="sm:w-48">
              <Select
                aria-label="Reminder type"
                value={type}
                onChange={(e) => setParam({ type: e.target.value === 'all' ? null : e.target.value })}
                options={[{ value: 'all', label: 'All types' }, ...Object.entries(reminderTypeLabels).map(([value, label]) => ({ value, label }))]}
              />
            </div>
          </div>

          {view === 'list' ? (
            <>
              <Tabs className="mb-4" value={tab} onChange={(v) => setParam({ tab: v === 'active' ? null : v })} tabs={TABS.map((t) => ({ ...t, count: counts[t.value] }))} />
              {filtered.filter((r) => matchesTab(r, tab)).length === 0 ? (
                <Card>
                  <EmptyState
                    icon={<BellOff />}
                    title={tab === 'overdue' ? 'Nothing overdue' : tab === 'completed' ? 'Nothing completed yet' : 'No reminders here'}
                    description={q || type !== 'all' ? 'Try a different search or type.' : 'Reminders are created automatically from contract dates, or add your own.'}
                    action={<Button variant="outline" leftIcon={<Plus className="size-4" />} onClick={() => openCreate()}>New reminder</Button>}
                  />
                </Card>
              ) : (
                <ReminderList rows={filtered.filter((r) => matchesTab(r, tab))} {...handlers} />
              )}
            </>
          ) : (
            <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
              <div className="xl:col-span-2">
                <ReminderCalendar
                  month={month}
                  selectedDay={day}
                  rows={filtered}
                  onNavigate={(c) =>
                    setParam(
                      {
                        ...(c.month !== undefined && { month: c.month === isoDate().slice(0, 7) ? null : c.month }),
                        ...(c.day !== undefined && { day: c.day }),
                      },
                      true,
                    )
                  }
                />
              </div>
              <div>
                <div className="mb-2 flex items-center justify-between gap-2 px-1">
                  <h2 className="text-sm font-semibold">{day ? formatDate(day) : 'Pick a day'}</h2>
                  {canAddOnDay && (
                    <Button variant="ghost" size="sm" leftIcon={<CalendarPlus className="size-4" />} onClick={() => openCreate(day!)}>
                      Add
                    </Button>
                  )}
                </div>
                {!day ? (
                  <Card className="p-5 text-sm text-fg-muted">Select a day to see its reminders.</Card>
                ) : dayRows.length === 0 ? (
                  <Card className="p-5 text-sm text-fg-muted">Nothing due on this day.</Card>
                ) : (
                  <ReminderList rows={dayRows} {...handlers} />
                )}
              </div>
            </div>
          )}
        </>
      )}

      {form && (
        <ReminderFormModal key={form.key} open mode={form.mode} initial={form.initial} contracts={contracts} onClose={() => setForm(null)} onSubmit={submitForm} />
      )}
    </>
  )
}
