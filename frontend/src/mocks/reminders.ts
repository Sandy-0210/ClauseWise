import type { Reminder } from '@/types'
import { daysFromNow } from './dates'

// Auto reminders must match the contract dates: notice deadline = expiry − notice period.
// Lease 101: expiry +12, notice 14 → −2.  Figma 106: expiry +26, notice 21 → +5.  WeWork 114: +80 − 30 → +50.

/** Mock reminders — most were "auto-created" from dates the AI extracted from contracts. */
export const mockReminders: Reminder[] = [
  { id: 1, contractId: 101, title: 'Give notice or lease auto-renews', reminderType: 'renewal_notice', dueDate: daysFromNow(-2), priority: 'high', status: 'pending', source: 'auto' },
  { id: 2, contractId: 106, title: 'Decide on Figma renewal (auto-renews)', reminderType: 'renewal_notice', dueDate: daysFromNow(5), priority: 'high', status: 'pending', source: 'auto' },
  { id: 3, contractId: 101, title: 'Monthly rent payment — ₹90,000', reminderType: 'payment', dueDate: daysFromNow(5), priority: 'medium', status: 'pending', source: 'auto' },
  { id: 4, contractId: 101, title: 'Office lease expires', reminderType: 'expiry', dueDate: daysFromNow(12), priority: 'high', status: 'pending', source: 'auto' },
  { id: 5, contractId: 103, title: 'Milestone 2 invoice due to Arjun', reminderType: 'payment', dueDate: daysFromNow(17), priority: 'medium', status: 'pending', source: 'auto' },
  { id: 6, contractId: 109, title: 'Review SOW deliverables with Lumen', reminderType: 'review', dueDate: daysFromNow(21), priority: 'low', status: 'pending', source: 'manual' },
  { id: 7, contractId: 106, title: 'Figma licence expires', reminderType: 'expiry', dueDate: daysFromNow(26), priority: 'medium', status: 'pending', source: 'auto' },
  { id: 8, contractId: 114, title: 'WeWork notice deadline', reminderType: 'renewal_notice', dueDate: daysFromNow(50), priority: 'medium', status: 'pending', source: 'auto' },
  { id: 9, contractId: 107, title: 'Loan EMI — ₹48,500', reminderType: 'payment', dueDate: daysFromNow(-8), priority: 'medium', status: 'completed', source: 'auto' },
]
