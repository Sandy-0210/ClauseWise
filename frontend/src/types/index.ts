/**
 * Shared TypeScript types.
 * These mirror the database design (docs/database-design.md) so that in Phase 7
 * the real API responses drop straight into the same shapes.
 */

export type RiskLevel = 'low' | 'medium' | 'high' | 'critical'

export interface User {
  id: number
  fullName: string
  email: string
  organization?: string
}

export type ContractType = 'nda' | 'rental' | 'employment' | 'service' | 'freelance' | 'loan' | 'partnership' | 'other'

export type ContractStatus = 'draft' | 'processing' | 'active' | 'expiring_soon' | 'expired' | 'terminated' | 'archived'

/** Mirrors the `contracts` table. Dates are ISO strings ("2027-03-31"), as JSON APIs send them. */
export interface Contract {
  id: number
  title: string
  contractType: ContractType
  status: ContractStatus
  counterparty: string
  effectiveDate: string
  expiryDate: string | null
  autoRenewal: boolean | null
  noticePeriodDays: number | null
  contractValue: number | null
  currency: string
  riskScore: number | null
  riskLevel: RiskLevel | null
  /** Count of open risks found by AI (derived from `risk_assessments`). */
  openRisks: number
  isFavorite: boolean
  createdAt: string
}

export type ReminderType = 'expiry' | 'renewal_notice' | 'payment' | 'review' | 'custom'
export type ReminderStatus = 'pending' | 'completed' | 'snoozed' | 'dismissed'
export type Priority = 'low' | 'medium' | 'high'

/** Mirrors the `reminders` table. */
export interface Reminder {
  id: number
  contractId: number | null
  title: string
  reminderType: ReminderType
  dueDate: string
  priority: Priority
  status: ReminderStatus
  source: 'auto' | 'manual'
}

export type ActivityAction = 'uploaded' | 'analyzed' | 'risk_found' | 'reminder_created' | 'chat' | 'report_generated'

/** Mirrors the `activity_logs` table. */
export interface Activity {
  id: number
  action: ActivityAction
  message: string
  contractId: number | null
  createdAt: string
}
