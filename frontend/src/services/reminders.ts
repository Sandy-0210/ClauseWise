import type { Priority, Reminder, ReminderType } from '@/types'
import { api } from './api'
import { emitChange } from './changes'
import { listAllContracts } from './contracts'
import { toReminder, type ApiReminder } from './mappers'

/**
 * Step 7.3 — reminders on the real API (moved here from 7.5: the dashboard, the sidebar badge and the bell all
 * show reminders, so they had to be real together). The ONE place that changes reminders; every change calls
 * emitChange('reminders') so the badge, bell, dashboard and Reminders page reload.
 *
 *   GET    /reminders                 listReminders
 *   GET    /reminders/badge           reminderBadgeCount
 *   POST   /reminders                 createReminder
 *   PATCH  /reminders/{id}            updateReminder
 *   POST   /reminders/{id}/complete · /reopen · /snooze · /restore
 *   DELETE /reminders/{id}            deleteReminder (a soft delete, so Undo can bring it back)
 */

export interface ReminderRow extends Reminder {
  contractTitle: string | null
}

export interface ReminderInput {
  title: string
  dueDate: string
  reminderType: ReminderType
  priority: Priority
  contractId: number | null
}

type ApiReminderRow = ApiReminder & { contract_title: string | null }

const toRow = (r: ApiReminderRow): ReminderRow => ({ ...toReminder(r), contractTitle: r.contract_title })

function toBody(input: Partial<ReminderInput>) {
  return Object.fromEntries(
    Object.entries({
      title: input.title,
      due_date: input.dueDate,
      reminder_type: input.reminderType,
      priority: input.priority,
      contract_id: input.contractId,
    }).filter(([, v]) => v !== undefined),
  )
}

async function change<T>(request: Promise<T>): Promise<T> {
  const result = await request
  emitChange('reminders')
  return result
}

export async function listReminders(): Promise<ReminderRow[]> {
  const rows = await api.get<ApiReminderRow[]>('/reminders')
  return rows.filter((r) => r.status !== 'dismissed').map(toRow)
}

/** Contracts a reminder can be linked to (for the form's dropdown): everything not archived. */
export async function listReminderContracts(): Promise<{ id: number; title: string }[]> {
  return (await listAllContracts({ status: 'all', sortBy: 'title', order: 'asc' })).map((c) => ({ id: c.id, title: c.title }))
}

export async function createReminder(input: ReminderInput): Promise<Reminder> {
  return change(api.post<ApiReminderRow>('/reminders', toBody(input)).then(toReminder))
}

export async function updateReminder(id: number, patch: Partial<ReminderInput>): Promise<void> {
  await change(api.patch(`/reminders/${id}`, toBody(patch)))
}

export async function completeReminder(id: number): Promise<void> {
  await change(api.post(`/reminders/${id}/complete`))
}

export async function reopenReminder(id: number): Promise<void> {
  await change(api.post(`/reminders/${id}/reopen`))
}

/** Push the due date forward (the API snoozes overdue reminders from TODAY, others from their due date). → new date */
export async function snoozeReminder(id: number, days: number): Promise<string> {
  return (await change(api.post<ApiReminderRow>(`/reminders/${id}/snooze`, { days }))).due_date
}

/** A soft delete: the reminder can come back with restoreReminder(id) (the Undo button). */
export async function deleteReminder(id: number): Promise<void> {
  await change(api.delete(`/reminders/${id}`))
}

/** Undo a delete. */
export async function restoreReminder(id: number): Promise<void> {
  await change(api.post(`/reminders/${id}/restore`))
}

/** Badge number: pending reminders that are overdue or due within 7 days (counted by the API). */
export async function reminderBadgeCount(): Promise<number> {
  return (await api.get<{ count: number }>('/reminders/badge')).count
}
