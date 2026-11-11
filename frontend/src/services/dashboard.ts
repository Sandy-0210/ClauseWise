import { mockActivity } from '@/mocks/activity'
import { mockContracts } from '@/mocks/contracts'
import { mockReminders } from '@/mocks/reminders'
import { daysUntil, parseDate } from '@/lib/format'
import type { Activity, Contract, ContractType, Reminder, RiskLevel } from '@/types'
import { mockDelay } from './mockApi'

/**
 * Dashboard service.
 * ------------------
 * Pages never touch mock data directly — they call these functions.
 * Phase 1: compute everything from mock data (like the backend will).
 * Phase 7: replace the body of each function with a fetch to
 *          GET /api/v1/dashboard/stats, /dashboard/charts, /dashboard/activity, /reminders/upcoming.
 * The page code stays exactly the same.
 */

export interface DashboardStats {
  totalContracts: number
  activeContracts: number
  expiringIn30Days: number
  highRiskContracts: number
  openRisks: number
  portfolioValue: number
}

export interface DashboardData {
  stats: DashboardStats
  riskDistribution: { level: RiskLevel; count: number }[]
  contractsByType: { type: ContractType; count: number }[]
  /** Contracts expiring per month, for the next 12 months. */
  expiryTimeline: { month: string; label: string; count: number; titles: string[] }[]
  /** Pending reminders that are overdue or due in the next 30 days. */
  upcomingDeadlines: (Reminder & { contractTitle: string | null })[]
  /** Contracts with the highest AI risk score. */
  needsAttention: Contract[]
  recentActivity: Activity[]
}

// In-memory copy so "Mark done" survives navigating away and back (until page reload).
let reminders = [...mockReminders]

const RISK_ORDER: RiskLevel[] = ['critical', 'high', 'medium', 'low']

export async function getDashboard(): Promise<DashboardData> {
  await mockDelay()
  const contracts = mockContracts
  const live = contracts.filter((c) => c.status !== 'expired' && c.status !== 'terminated' && c.status !== 'archived')
  const titleById = new Map(contracts.map((c) => [c.id, c.title]))

  const stats: DashboardStats = {
    totalContracts: contracts.length,
    activeContracts: contracts.filter((c) => c.status === 'active' || c.status === 'expiring_soon').length,
    expiringIn30Days: live.filter((c) => c.expiryDate && daysUntil(c.expiryDate) >= 0 && daysUntil(c.expiryDate) <= 30).length,
    highRiskContracts: live.filter((c) => c.riskLevel === 'high' || c.riskLevel === 'critical').length,
    openRisks: live.reduce((sum, c) => sum + c.openRisks, 0),
    portfolioValue: live.reduce((sum, c) => sum + (c.contractValue ?? 0), 0),
  }

  const riskDistribution = RISK_ORDER.map((level) => ({
    level,
    count: live.filter((c) => c.riskLevel === level).length,
  }))

  const typeCounts = new Map<ContractType, number>()
  for (const c of contracts) typeCounts.set(c.contractType, (typeCounts.get(c.contractType) ?? 0) + 1)
  const contractsByType = [...typeCounts].map(([type, count]) => ({ type, count })).sort((a, b) => b.count - a.count)

  // Bucket expiry dates into the next 12 calendar months.
  const now = new Date()
  const expiryTimeline = Array.from({ length: 12 }, (_, i) => {
    const d = new Date(now.getFullYear(), now.getMonth() + i, 1)
    const month = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
    const expiring = live.filter((c) => c.expiryDate?.startsWith(month) && daysUntil(c.expiryDate) >= 0)
    return {
      month,
      label: d.toLocaleDateString('en-IN', { month: 'short' }),
      count: expiring.length,
      titles: expiring.map((c) => c.title),
    }
  })

  const upcomingDeadlines = reminders
    .filter((r) => r.status === 'pending' && daysUntil(r.dueDate) <= 30)
    .sort((a, b) => parseDate(a.dueDate).getTime() - parseDate(b.dueDate).getTime())
    .map((r) => ({ ...r, contractTitle: r.contractId ? (titleById.get(r.contractId) ?? null) : null }))

  const needsAttention = live
    .filter((c) => c.riskScore !== null)
    .sort((a, b) => (b.riskScore ?? 0) - (a.riskScore ?? 0))
    .slice(0, 5)

  return {
    stats,
    riskDistribution,
    contractsByType,
    expiryTimeline,
    upcomingDeadlines,
    needsAttention,
    recentActivity: mockActivity,
  }
}

/** Phase 7: POST /api/v1/reminders/{id}/complete */
export async function completeReminder(id: number): Promise<void> {
  await mockDelay(300)
  reminders = reminders.map((r) => (r.id === id ? { ...r, status: 'completed' } : r))
}
