import type { ContractType } from '@/types'

/** "2026-12-01" -> Date at local noon (avoids timezone off-by-one-day bugs). */
export function parseDate(iso: string): Date {
  return new Date(iso.length === 10 ? `${iso}T12:00:00` : iso)
}

/** Local calendar date as "YYYY-MM-DD" (toISOString() would use UTC and can be off by a day in India). */
export function isoDate(d: Date = new Date()): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** "2026-11-12" + 7 → "2026-11-19" */
export function addDays(iso: string, days: number): string {
  const d = parseDate(iso)
  d.setDate(d.getDate() + days)
  return isoDate(d)
}

/** Whole days from today until `iso` (negative = in the past). */
export function daysUntil(iso: string): number {
  const today = new Date()
  today.setHours(12, 0, 0, 0)
  return Math.round((parseDate(iso).getTime() - today.getTime()) / 86_400_000)
}

/** "3 Dec 2026" */
export function formatDate(iso: string): string {
  return parseDate(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

/** "Today", "Tomorrow", "In 12 days", "2 days overdue" */
export function formatDueIn(iso: string): string {
  const d = daysUntil(iso)
  if (d === 0) return 'Today'
  if (d === 1) return 'Tomorrow'
  if (d === -1) return '1 day overdue'
  return d > 0 ? `In ${d} days` : `${-d} days overdue`
}

/** "5 min ago", "3 h ago", "Yesterday", "3 days ago" */
export function formatRelativeTime(iso: string): string {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60_000)
  if (minutes < 1) return 'Just now'
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} h ago`
  const days = Math.round(hours / 24)
  return days === 1 ? 'Yesterday' : `${days} days ago`
}

/**
 * Indian-style compact money: ₹1.2 Cr, ₹48.5 L, ₹90K.
 * (1 lakh = 1,00,000 ; 1 crore = 1,00,00,000.)
 */
export function formatCompactINR(value: number): string {
  if (value >= 1e7) return `₹${(value / 1e7).toFixed(2)} Cr` // crores keep 2 decimals: ₹1.00 Cr, not a rounded "₹1 Cr"
  if (value >= 1e5) return `₹${trim(value / 1e5)} L`
  if (value >= 1e3) return `₹${trim(value / 1e3)}K`
  return `₹${value}`
}

function trim(n: number) {
  return n.toFixed(n >= 100 ? 0 : 1).replace(/\.0$/, '')
}

export const contractTypeLabels: Record<ContractType, string> = {
  nda: 'NDA',
  rental: 'Rental / Lease',
  employment: 'Employment',
  service: 'Service / Vendor',
  freelance: 'Freelance',
  loan: 'Loan',
  partnership: 'Partnership',
  other: 'Other',
}
