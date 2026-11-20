/**
 * Shared TypeScript types.
 * These mirror the database design (docs/database-design.md). The API's snake_case records are converted into
 * them in one place, services/mappers.ts (Phase 7).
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
  counterparty: string | null
  effectiveDate: string | null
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

// ---------- Contract analysis (Contract Details page) ----------

export type ClauseType =
  | 'termination' | 'payment' | 'confidentiality' | 'indemnity' | 'liability' | 'non_compete'
  | 'non_solicitation' | 'renewal' | 'governing_law' | 'dispute_resolution' | 'intellectual_property'
  | 'force_majeure' | 'warranty' | 'assignment' | 'security_deposit' | 'maintenance' | 'other'

/** Mirrors the `clauses` table. */
export interface Clause {
  id: number
  clauseType: ClauseType
  title: string
  /** Exact wording from the PDF. */
  originalText: string
  /** Explanation in simple English; null when none was written yet. */
  plainEnglish: string | null
  /** Who wrote plainEnglish: 'ai' (check it against the clause) or 'user' (your own correction). */
  plainEnglishSource?: 'ai' | 'user' | null
  pageNumber: number
  importance: 'low' | 'medium' | 'high'
  /** 0–1: how sure the AI is about the classification. */
  confidence: number
}

export type RiskCategory = 'financial' | 'legal' | 'operational' | 'compliance' | 'termination' | 'liability' | 'privacy' | 'other'
export type RiskReviewStatus = 'open' | 'reviewed' | 'accepted' | 'dismissed'

/** Mirrors the `risk_assessments` table. */
export interface RiskAssessment {
  id: number
  clauseId: number | null
  title: string
  category: RiskCategory
  severity: RiskLevel
  explanation: string
  /** Suggested action or question to ask the other party. */
  recommendation: string | null
  pageNumber: number
  reviewStatus: RiskReviewStatus
}

export type EntityType =
  | 'party' | 'effective_date' | 'expiry_date' | 'renewal_date' | 'notice_period' | 'payment_amount'
  | 'payment_due' | 'governing_law' | 'jurisdiction' | 'signatory' | 'security_deposit' | 'other'

/** Mirrors the `extracted_entities` table. */
export interface ExtractedEntity {
  id: number
  entityType: EntityType
  label: string
  /** As written in the contract, e.g. "two (2) months". */
  rawValue: string
  /** Machine-friendly value, e.g. "60" (days) or "2027-03-31". */
  normalizedValue: string | null
  pageNumber: number
  confidence: number
  userVerified: boolean
}

/** Mirrors the `payment_obligations` table. */
export interface PaymentObligation {
  id: number
  description: string
  amount: number
  currency: string
  frequency: 'one_time' | 'monthly' | 'quarterly' | 'half_yearly' | 'yearly' | 'milestone' | 'other'
  nextDueDate: string | null
  dueRule: string | null
  pageNumber: number
}

/** Mirrors the `documents` table (+ extracted pages for the preview). */
export interface ContractDocument {
  id: number
  originalFilename: string
  fileSizeBytes: number
  pageCount: number
  isScanned: boolean
  status: 'uploaded' | 'extracting' | 'chunking' | 'embedding' | 'analyzing' | 'completed' | 'failed'
  uploadedAt: string
  /** Extracted text per page (from `document_pages`). */
  pages: { pageNumber: number; text: string }[]
}

/** Everything the Contract Details page shows — like GET /contracts/{id} + its sub-resources. */
export interface ContractDetails {
  contract: Contract
  executiveSummary: string
  detailedSummary: string[]
  governingLaw: string | null
  entities: ExtractedEntity[]
  clauses: Clause[]
  risks: RiskAssessment[]
  payments: PaymentObligation[]
  documents: ContractDocument[]
  reminders: Reminder[]
}

// ---------- AI Assistant (chat_sessions, chat_messages, chat_message_sources) ----------

/** One citation behind an answer: which document and page the evidence came from. */
export interface ChatSource {
  /** The number shown in the answer, e.g. [1]. */
  index: number
  /** null if the contract was deleted after the answer (the citation itself is kept). */
  contractId: number | null
  contractTitle: string
  documentId: number | null
  fileName: string
  pageNumber: number
  /** The exact passage that was used (shown so the user can check it). */
  snippet: string
  /** Retrieval relevance 0–1 (cosine similarity in Phase 5; a keyword score for now). */
  score: number
}

export interface ChatMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  sources: ChatSource[]
  /** false = the assistant found no supporting evidence and said so. */
  grounded: boolean
  /** The user pressed Stop before the answer finished. */
  stopped?: boolean
  feedback?: 'up' | 'down' | null
  createdAt: string
}

export interface ChatSession {
  id: number
  title: string
  /** 'all' = every contract you own; 'selected' = only contractIds. */
  scope: 'all' | 'selected'
  contractIds: number[]
  messages: ChatMessage[]
  createdAt: string
  updatedAt: string
}

// ---------- Reports (the `reports` table; `content` is a JSON snapshot) ----------

export type ReportKind = 'contract' | 'portfolio'
export type ReportSection = 'summary' | 'key_terms' | 'clauses' | 'risks' | 'payments_dates'

/** A contract report frozen at generation time — later edits to the contract don't change it. */
export interface ContractReportContent {
  kind: 'contract'
  contract: { id: number; title: string; contractType: ContractType; counterparty: string | null; status: ContractStatus; riskScore: number | null; riskLevel: RiskLevel | null; contractValue: number | null }
  sections: ReportSection[]
  executiveSummary: string
  detailedSummary: string[]
  keyTerms: { label: string; value: string; page: number; verified: boolean }[]
  clauses: { title: string; clauseType: ClauseType; plainEnglish: string | null; plainEnglishSource?: 'ai' | 'user' | null; importance: Clause['importance']; page: number }[]
  risks: { title: string; severity: RiskLevel; category: RiskCategory; explanation: string; recommendation: string | null; page: number; reviewStatus: RiskReviewStatus }[]
  payments: { description: string; amount: number; frequency: PaymentObligation['frequency']; dueRule: string | null; page: number }[]
  dates: { label: string; date: string }[]
}

export interface PortfolioReportContent {
  kind: 'portfolio'
  totals: { contracts: number; active: number; portfolioValue: number; openRisks: number; expiringIn30Days: number; overdueReminders: number }
  byType: { type: ContractType; count: number }[]
  riskDistribution: { level: RiskLevel; count: number }[]
  riskiest: { title: string; riskScore: number; riskLevel: RiskLevel; openRisks: number }[]
  expiring: { title: string; expiryDate: string; autoRenewal: boolean | null }[]
  upcoming: { title: string; contractTitle: string | null; dueDate: string }[]
}

export interface Report {
  id: number
  kind: ReportKind
  title: string
  contractId: number | null
  generatedAt: string
  content: ContractReportContent | PortfolioReportContent
}

// ---------- Settings ----------

export interface UserSettings {
  notifications: {
    emailReminders: boolean
    /** How many days before a deadline the email goes out. */
    remindDaysBefore: 1 | 3 | 7 | 14
    weeklyDigest: boolean
    inAppAlerts: boolean
  }
  ai: {
    /** How the assistant phrases explanations. */
    explanationStyle: 'simple' | 'standard' | 'legal'
    answerLength: 'concise' | 'detailed'
    defaultScope: 'all' | 'ask'
  }
}
