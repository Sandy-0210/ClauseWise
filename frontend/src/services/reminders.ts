import { db, emitDbChange } from '@/mocks/db'
import { addDays, daysUntil } from '@/lib/format'
import type { Priority, Reminder, ReminderType } from '@/types'
import { mockDelay } from './mockApi'

/**
 * Reminders service — the ONE place that changes reminders (mirrors /api/v1/reminders).
 * Every write calls emitDbChange() so the sidebar badge and other open views update.
 *
 *   GET    /reminders                 listReminders
 *   POST   /reminders                 createReminder
 *   PATCH  /reminders/{id}            updateReminder / snoozeReminder / reopenReminder
 *   POST   /reminders/{id}/complete   completeReminder
 *   DELETE /reminders/{id}            deleteReminder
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

const nextId = () => Math.max(0, ...db.reminders.map((r) => r.id)) + 1

function find(id: number): Reminder {
  const r = db.reminders.find((x) => x.id === id)
  if (!r) throw new Error('Reminder not found')
  return r
}

export async function listReminders(): Promise<ReminderRow[]> {
  await mockDelay(350)
  const titles = new Map(db.contracts.map((c) => [c.id, c.title]))
  return db.reminders
    .filter((r) => r.status !== 'dismissed')
    .map((r) => ({ ...r, contractTitle: r.contractId ? (titles.get(r.contractId) ?? null) : null }))
}

/** Contracts a reminder can be linked to (for the form's dropdown). */
export function listReminderContracts(): { id: number; title: string }[] {
  return db.contracts.filter((c) => c.status !== 'archived').map((c) => ({ id: c.id, title: c.title }))
}

export async function createReminder(input: ReminderInput): Promise<Reminder> {
  await mockDelay(300)
  const reminder: Reminder = { ...input, id: nextId(), status: 'pending', source: 'manual' }
  db.reminders.push(reminder)
  emitDbChange()
  return { ...reminder }
}

export async function updateReminder(id: number, patch: Partial<ReminderInput>): Promise<void> {
  await mockDelay(250)
  Object.assign(find(id), patch)
  emitDbChange()
}

export async function completeReminder(id: number): Promise<void> {
  await mockDelay(250)
  find(id).status = 'completed'
  emitDbChange()
}

export async function reopenReminder(id: number): Promise<void> {
  await mockDelay(200)
  find(id).status = 'pending'
  emitDbChange()
}

/** Push the due date forward. Overdue reminders snooze from TODAY, others from their due date. */
export async function snoozeReminder(id: number, days: number): Promise<string> {
  await mockDelay(200)
  const r = find(id)
  const from = daysUntil(r.dueDate) < 0 ? addDays(r.dueDate, -daysUntil(r.dueDate)) : r.dueDate
  r.dueDate = addDays(from, days)
  r.status = 'pending'
  emitDbChange()
  return r.dueDate
}

export async function deleteReminder(id: number): Promise<Reminder> {
  await mockDelay(250)
  const r = find(id)
  db.reminders = db.reminders.filter((x) => x.id !== id)
  emitDbChange()
  return { ...r }
}

/** Put a deleted reminder back exactly as it was (for Undo). */
export async function restoreReminder(r: Reminder): Promise<void> {
  await mockDelay(150)
  db.reminders.push(r)
  emitDbChange()
}

/** Badge number: pending reminders that are overdue or due within 7 days. Synchronous — read by useSyncExternalStore. */
export function urgentReminderCount(): number {
  return db.reminders.filter((r) => r.status === 'pending' && daysUntil(r.dueDate) <= 7).length
}
