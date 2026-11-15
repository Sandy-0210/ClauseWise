import { parseDate } from '@/lib/format'
import type { ContractDetails, ReminderType } from '@/types'

export interface TimelineEvent {
  date: string
  title: string
  detail: string
  kind: 'start' | 'payment' | 'notice' | 'expiry' | 'reminder'
  /** What a reminder created from this event would be. */
  reminderType: ReminderType
}

/** Collect every dated thing about the contract into one chronological list. */
export function buildTimeline(data: ContractDetails): TimelineEvent[] {
  const c = data.contract
  const events: TimelineEvent[] = c.effectiveDate ? [{ date: c.effectiveDate, title: 'Contract starts', detail: 'Effective date', kind: 'start', reminderType: 'review' }] : []
  for (const p of data.payments) {
    if (p.nextDueDate) events.push({ date: p.nextDueDate, title: p.description, detail: `₹${Math.round(p.amount).toLocaleString('en-IN')} · ${p.dueRule ?? ''}`, kind: 'payment', reminderType: 'payment' })
  }
  if (c.expiryDate && c.noticePeriodDays) {
    const d = parseDate(c.expiryDate)
    d.setDate(d.getDate() - c.noticePeriodDays)
    const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
    events.push({
      date: iso,
      title: c.autoRenewal ? 'Last day to stop auto-renewal' : 'Last day to give notice',
      detail: `${c.noticePeriodDays} days before expiry`,
      kind: 'notice',
      reminderType: 'renewal_notice',
    })
  }
  if (c.expiryDate) events.push({ date: c.expiryDate, title: 'Contract ends', detail: c.autoRenewal ? 'Renews automatically unless notice is given' : 'Expiry date', kind: 'expiry', reminderType: 'expiry' })
  for (const r of data.reminders) {
    if (r.status === 'pending' && r.source === 'manual') events.push({ date: r.dueDate, title: r.title, detail: 'Your reminder', kind: 'reminder', reminderType: r.reminderType })
  }
  return events.sort((a, b) => a.date.localeCompare(b.date))
}
