import { db, emitDbChange } from '@/mocks/db'
import { mockActivity } from '@/mocks/activity'
import { daysUntil, formatDate } from '@/lib/format'
import type { ContractReportContent, ContractType, PortfolioReportContent, Report, ReportSection, RiskLevel } from '@/types'
import { analysisFor } from './contractDetails'
import { advanceJobs } from './documents'
import { mockDelay } from './mockApi'

/**
 * Reports service — mirrors /api/v1/reports.
 *   GET    /reports               listReports
 *   POST   /reports               generateReport  → builds a JSON snapshot (reports.content)
 *   GET    /reports/{id}          getReport
 *   GET    /reports/{id}/download Phase 7: server renders a real PDF (e.g. WeasyPrint); Phase 1 uses the browser's print-to-PDF
 *   DELETE /reports/{id}          deleteReport
 */

export const ALL_SECTIONS: ReportSection[] = ['summary', 'key_terms', 'risks', 'clauses', 'payments_dates'] // same order as the printed report

const LIVE = (status: string) => !['archived', 'processing', 'draft'].includes(status)
const nextId = (list: Report[]) => Math.max(0, ...list.map((r) => r.id)) + 1

function contractSnapshot(contractId: number, sections: ReportSection[]): ContractReportContent {
  const c = db.contracts.find((x) => x.id === contractId)
  if (!c) throw new Error('Contract not found')
  if (!LIVE(c.status) && c.status !== 'archived') throw new Error('This contract has not been analysed yet.')
  const a = analysisFor(c)
  const dates: ContractReportContent['dates'] = c.effectiveDate ? [{ label: 'Effective date', date: c.effectiveDate }] : []
  if (c.expiryDate && c.noticePeriodDays) {
    const d = new Date(`${c.expiryDate}T12:00:00`)
    d.setDate(d.getDate() - c.noticePeriodDays)
    dates.push({ label: c.autoRenewal ? 'Last day to stop auto-renewal' : 'Last day to give notice', date: `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}` })
  }
  if (c.expiryDate) dates.push({ label: 'Expiry date', date: c.expiryDate })
  for (const p of a.payments) if (p.nextDueDate) dates.push({ label: `Next: ${p.description}`, date: p.nextDueDate })
  dates.sort((x, y) => x.date.localeCompare(y.date))

  return {
    kind: 'contract',
    contract: { id: c.id, title: c.title, contractType: c.contractType, counterparty: c.counterparty, status: c.status, riskScore: c.riskScore, riskLevel: c.riskLevel, contractValue: c.contractValue },
    sections,
    executiveSummary: a.executiveSummary,
    detailedSummary: a.detailedSummary,
    keyTerms: a.entities.map((e) => ({
      label: e.label,
      value: e.entityType.endsWith('_date') && e.normalizedValue ? formatDate(e.normalizedValue) : e.entityType === 'notice_period' && e.normalizedValue ? `${e.normalizedValue} days` : e.rawValue,
      page: e.pageNumber,
      verified: e.userVerified,
    })),
    clauses: a.clauses.map((cl) => ({ title: cl.title, clauseType: cl.clauseType, plainEnglish: cl.plainEnglish, importance: cl.importance, page: cl.pageNumber })),
    risks: a.risks.map((r) => ({ title: r.title, severity: r.severity, category: r.category, explanation: r.explanation, recommendation: r.recommendation, page: r.pageNumber, reviewStatus: r.reviewStatus })),
    payments: a.payments.map((p) => ({ description: p.description, amount: p.amount, frequency: p.frequency, dueRule: p.dueRule, page: p.pageNumber })),
    dates,
  }
}

function portfolioSnapshot(): PortfolioReportContent {
  const live = db.contracts.filter((c) => LIVE(c.status) && c.status !== 'expired')
  const byType = new Map<ContractType, number>()
  for (const c of live) byType.set(c.contractType, (byType.get(c.contractType) ?? 0) + 1)
  const levels: RiskLevel[] = ['critical', 'high', 'medium', 'low']
  const titles = new Map(db.contracts.map((c) => [c.id, c.title]))
  return {
    kind: 'portfolio',
    totals: {
      contracts: live.length,
      active: live.filter((c) => c.status === 'active' || c.status === 'expiring_soon').length,
      portfolioValue: live.reduce((s, c) => s + (c.contractValue ?? 0), 0),
      openRisks: live.reduce((s, c) => s + c.openRisks, 0),
      expiringIn30Days: live.filter((c) => c.expiryDate && daysUntil(c.expiryDate) >= 0 && daysUntil(c.expiryDate) <= 30).length,
      overdueReminders: db.reminders.filter((r) => r.status === 'pending' && daysUntil(r.dueDate) < 0).length,
    },
    byType: [...byType].map(([type, count]) => ({ type, count })).sort((a, b) => b.count - a.count),
    riskDistribution: levels.map((level) => ({ level, count: live.filter((c) => c.riskLevel === level).length })),
    riskiest: live
      .filter((c) => c.riskScore !== null && c.riskLevel)
      .sort((a, b) => b.riskScore! - a.riskScore!)
      .slice(0, 5)
      .map((c) => ({ title: c.title, riskScore: c.riskScore!, riskLevel: c.riskLevel!, openRisks: c.openRisks })),
    expiring: live
      .filter((c) => c.expiryDate && daysUntil(c.expiryDate) >= 0 && daysUntil(c.expiryDate) <= 90)
      .sort((a, b) => a.expiryDate!.localeCompare(b.expiryDate!))
      .map((c) => ({ title: c.title, expiryDate: c.expiryDate!, autoRenewal: c.autoRenewal })),
    upcoming: db.reminders
      .filter((r) => r.status === 'pending' && daysUntil(r.dueDate) <= 30)
      .sort((a, b) => a.dueDate.localeCompare(b.dueDate))
      .slice(0, 8)
      .map((r) => ({ title: r.title, contractTitle: r.contractId ? (titles.get(r.contractId) ?? null) : null, dueDate: r.dueDate })),
  }
}

function build(kind: Report['kind'], contractId: number | null, sections: ReportSection[], id: number, generatedAt: string): Report {
  if (kind === 'contract') {
    const content = contractSnapshot(contractId!, sections)
    return { id, kind, title: `${content.contract.title} — Contract report`, contractId, generatedAt, content }
  }
  return { id, kind, title: `Portfolio summary — ${formatDate(generatedAt)}`, contractId: null, generatedAt, content: portfolioSnapshot() }
}

/** Two example reports the first time Reports is opened (the activity feed already mentions one). */
function reports(): Report[] {
  if (db.reports) return db.reports
  advanceJobs()
  db.reports = []
  const ago = (h: number) => new Date(Date.now() - h * 3_600_000).toISOString()
  db.reports.push(build('contract', 103, ALL_SECTIONS, 1, ago(50)))
  db.reports.push(build('portfolio', null, ALL_SECTIONS, 2, ago(170)))
  return db.reports
}

export type ReportSummary = Omit<Report, 'content'> & { riskLevel: RiskLevel | null }

export async function listReports(): Promise<ReportSummary[]> {
  await mockDelay(300)
  return [...reports()]
    .sort((a, b) => b.generatedAt.localeCompare(a.generatedAt))
    .map(({ content, ...rest }) => ({ ...rest, riskLevel: content.kind === 'contract' ? content.contract.riskLevel : null }))
}

export async function getReport(id: number): Promise<Report | null> {
  await mockDelay(350)
  const r = reports().find((x) => x.id === id)
  return r ? structuredClone(r) : null
}

/** Contracts that can be reported on (analysed ones). */
export function listReportableContracts(): { id: number; title: string }[] {
  advanceJobs()
  return db.contracts.filter((c) => LIVE(c.status) && c.riskLevel).map((c) => ({ id: c.id, title: c.title }))
}

/**
 * Generate a report. `onStep` reports progress so the UI can show what's happening.
 * Phase 6/7: the server may call the LLM for an executive summary; here we only reuse stored analysis.
 */
export async function generateReport(input: { kind: Report['kind']; contractId: number | null; sections: ReportSection[] }, onStep?: (step: string, pct: number) => void): Promise<Report> {
  const steps = input.kind === 'contract' ? ['Collecting the contract analysis', 'Writing the summary', 'Formatting the report'] : ['Collecting portfolio data', 'Calculating totals and risks', 'Formatting the report']
  for (const [i, s] of steps.entries()) {
    onStep?.(s, Math.round((i / steps.length) * 100))
    await mockDelay(550)
  }
  const list = reports()
  const report = build(input.kind, input.contractId, input.sections, nextId(list), new Date().toISOString())
  list.push(report)
  mockActivity.unshift({ id: Date.now(), action: 'report_generated', message: `Generated report: ${report.title}`, contractId: report.contractId, createdAt: report.generatedAt })
  emitDbChange()
  onStep?.('Done', 100)
  return structuredClone(report)
}

export async function deleteReport(id: number): Promise<void> {
  await mockDelay(200)
  db.reports = reports().filter((r) => r.id !== id)
  emitDbChange()
}
