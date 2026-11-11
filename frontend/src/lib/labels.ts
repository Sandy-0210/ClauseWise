import type { ClauseType, PaymentObligation, ReminderType, RiskCategory, RiskReviewStatus } from '@/types'

/** Human-readable names for database enum values (one place, reused by every page). */

export const clauseTypeLabels: Record<ClauseType, string> = {
  termination: 'Termination',
  payment: 'Payment',
  confidentiality: 'Confidentiality',
  indemnity: 'Indemnity',
  liability: 'Liability',
  non_compete: 'Non-compete',
  non_solicitation: 'Non-solicitation',
  renewal: 'Renewal',
  governing_law: 'Governing law',
  dispute_resolution: 'Dispute resolution',
  intellectual_property: 'Intellectual property',
  force_majeure: 'Force majeure',
  warranty: 'Warranty',
  assignment: 'Assignment',
  security_deposit: 'Security deposit',
  maintenance: 'Maintenance',
  other: 'Other',
}

export const riskCategoryLabels: Record<RiskCategory, string> = {
  financial: 'Financial',
  legal: 'Legal',
  operational: 'Operational',
  compliance: 'Compliance',
  termination: 'Termination',
  liability: 'Liability',
  privacy: 'Privacy & data',
  other: 'Other',
}

export const reviewStatusLabels: Record<RiskReviewStatus, string> = {
  open: 'Open',
  reviewed: 'Reviewed',
  accepted: 'Accepted',
  dismissed: 'Dismissed',
}

export const reminderTypeLabels: Record<ReminderType, string> = {
  expiry: 'Expiry',
  renewal_notice: 'Renewal notice',
  payment: 'Payment',
  review: 'Review',
  custom: 'Custom',
}

export const frequencyLabels: Record<PaymentObligation['frequency'], string> = {
  one_time: 'One-time',
  monthly: 'Monthly',
  quarterly: 'Quarterly',
  half_yearly: 'Every 6 months',
  yearly: 'Yearly',
  milestone: 'Milestone',
  other: 'Other',
}
