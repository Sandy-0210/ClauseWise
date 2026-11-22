/**
 * Step 7.1 — the API speaks Python's snake_case (`contract_type`), the frontend TypeScript's camelCase (`contractType`).
 * These functions convert one record at a time, and they are the ONLY place that knows the API's field names.
 *
 * Why explicit functions instead of a generic "convert every key" helper:
 * - TypeScript checks each field, so a renamed API field shows up as a compile error, not as `undefined` on screen;
 * - some values need real conversion: money arrives as an exact decimal STRING ("240000.00", because a float could
 *   turn it into 239999.99999); confidence too ("0.95").
 * The `Api…` interfaces copy the backend's Pydantic schemas (backend/app/schemas/…).
 */
import type {
  Activity,
  ActivityAction,
  Clause,
  ClauseType,
  Contract,
  ContractStatus,
  ContractType,
  EntityType,
  ExtractedEntity,
  PaymentObligation,
  Priority,
  Reminder,
  ReminderStatus,
  ReminderType,
  RiskAssessment,
  RiskCategory,
  RiskLevel,
  RiskReviewStatus,
  User,
} from '@/types'

/** "240000.00" → 240000. Amounts in this app are rupees with at most 2 decimals, well inside a JS number's exact range. */
export function decimal(value: string | number | null | undefined): number | null {
  if (value === null || value === undefined || value === '') return null
  const n = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(n) ? n : null
}

/** For sending money back: 240000 → "240000.00" (the API's DECIMAL(14,2)). */
export function toDecimalString(value: number | null): string | null {
  return value === null ? null : value.toFixed(2)
}

// ---------- user ----------

export interface ApiUser {
  id: number
  email: string
  full_name: string
  organization: string | null
  theme_preference: 'light' | 'dark' | 'system'
  created_at: string
}

export function toUser(u: ApiUser): User {
  return { id: u.id, fullName: u.full_name, email: u.email, organization: u.organization ?? undefined }
}

// ---------- contracts ----------

export interface ApiContract {
  id: number
  title: string
  contract_type: ContractType
  status: ContractStatus
  counterparty: string | null
  effective_date: string | null
  expiry_date: string | null
  auto_renewal: boolean | null
  notice_period_days: number | null
  contract_value: string | null
  currency: string
  risk_score: number | null
  risk_level: RiskLevel | null
  open_risks: number
  is_favorite: boolean
  created_at: string
  updated_at: string
}

export function toContract(c: ApiContract): Contract {
  return {
    id: c.id,
    title: c.title,
    contractType: c.contract_type,
    status: c.status,
    counterparty: c.counterparty,
    effectiveDate: c.effective_date,
    expiryDate: c.expiry_date,
    autoRenewal: c.auto_renewal,
    noticePeriodDays: c.notice_period_days,
    contractValue: decimal(c.contract_value),
    currency: c.currency,
    riskScore: c.risk_score,
    riskLevel: c.risk_level,
    openRisks: c.open_risks,
    isFavorite: c.is_favorite,
    createdAt: c.created_at,
  }
}

// ---------- reminders ----------

export interface ApiReminder {
  id: number
  contract_id: number | null
  title: string
  reminder_type: ReminderType
  due_date: string
  priority: Priority
  status: ReminderStatus
  source: 'auto' | 'manual'
}

export function toReminder(r: ApiReminder): Reminder {
  return {
    id: r.id,
    contractId: r.contract_id,
    title: r.title,
    reminderType: r.reminder_type,
    dueDate: r.due_date,
    priority: r.priority,
    status: r.status,
    source: r.source,
  }
}

// ---------- analysis results ----------

export interface ApiClause {
  id: number
  clause_type: ClauseType
  title: string
  original_text: string
  plain_english: string | null
  plain_english_source: 'ai' | 'user' | null
  page_number: number
  importance: Clause['importance']
  confidence: string | null
}

export function toClause(c: ApiClause): Clause {
  return {
    id: c.id,
    clauseType: c.clause_type,
    title: c.title,
    originalText: c.original_text,
    plainEnglish: c.plain_english,
    plainEnglishSource: c.plain_english_source,
    pageNumber: c.page_number,
    importance: c.importance,
    confidence: decimal(c.confidence) ?? 0,
  }
}

export interface ApiRisk {
  id: number
  clause_id: number | null
  title: string
  category: RiskCategory
  severity: RiskLevel
  explanation: string
  recommendation: string | null
  page_number: number
  review_status: RiskReviewStatus
}

export function toRisk(r: ApiRisk): RiskAssessment {
  return {
    id: r.id,
    clauseId: r.clause_id,
    title: r.title,
    category: r.category,
    severity: r.severity,
    explanation: r.explanation,
    recommendation: r.recommendation,
    pageNumber: r.page_number,
    reviewStatus: r.review_status,
  }
}

export interface ApiEntity {
  id: number
  entity_type: EntityType
  label: string
  raw_value: string
  normalized_value: string | null
  page_number: number
  confidence: string | null
  user_verified: boolean
}

export function toEntity(e: ApiEntity): ExtractedEntity {
  return {
    id: e.id,
    entityType: e.entity_type,
    label: e.label,
    rawValue: e.raw_value,
    normalizedValue: e.normalized_value,
    pageNumber: e.page_number,
    confidence: decimal(e.confidence) ?? 0,
    userVerified: e.user_verified,
  }
}

export interface ApiPayment {
  id: number
  description: string
  amount: string
  currency: string
  frequency: PaymentObligation['frequency']
  next_due_date: string | null
  due_rule: string | null
  page_number: number
}

export function toPayment(p: ApiPayment): PaymentObligation {
  return {
    id: p.id,
    description: p.description,
    amount: decimal(p.amount) ?? 0,
    currency: p.currency,
    frequency: p.frequency,
    nextDueDate: p.next_due_date,
    dueRule: p.due_rule,
    pageNumber: p.page_number,
  }
}

// ---------- activity ----------

export interface ApiActivity {
  id: number
  action: string
  message: string
  contract_id: number | null
  created_at: string
}

const ACTIONS: ActivityAction[] = ['uploaded', 'analyzed', 'risk_found', 'reminder_created', 'chat', 'report_generated']

/** null for an action this frontend doesn't know (a newer backend): better to leave it out than show the wrong icon. */
export function toActivity(a: ApiActivity): Activity | null {
  if (!(ACTIONS as string[]).includes(a.action)) return null
  return { id: a.id, action: a.action as ActivityAction, message: a.message, contractId: a.contract_id, createdAt: a.created_at }
}
