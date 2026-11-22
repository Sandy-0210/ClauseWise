import type { Activity, Contract, ContractType, Reminder, RiskLevel } from '@/types'
import { api } from './api'
import { decimal, toActivity, toContract, toReminder, type ApiActivity, type ApiContract, type ApiReminder } from './mappers'

/**
 * Step 7.3 — the Dashboard on the real API: ONE request, `GET /dashboard`, returns everything the page shows
 * (one loading state, one error state). The server does the counting; this file only renames fields.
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

interface ApiDashboard {
  stats: {
    total_contracts: number
    active_contracts: number
    expiring_in_30_days: number
    high_risk_contracts: number
    open_risks: number
    portfolio_value: string
  }
  risk_distribution: { level: RiskLevel; count: number }[]
  contracts_by_type: { type: ContractType; count: number }[]
  expiry_timeline: { month: string; count: number; titles: string[] }[]
  upcoming_deadlines: (ApiReminder & { contract_title: string | null })[]
  needs_attention: ApiContract[]
  recent_activity: ApiActivity[]
}

/** "2027-01" → "Jan" (the API sends the month; the reader's language decides how it looks). */
function monthLabel(month: string): string {
  const [year, m] = month.split('-').map(Number)
  return new Date(year!, m! - 1, 1).toLocaleDateString('en-IN', { month: 'short' })
}

// Several parts of the screen want the dashboard at the same moment (the page, the notifications bell): while one
// request is on its way, the others share it instead of asking again.
let inFlight: Promise<DashboardData> | null = null

export function getDashboard(): Promise<DashboardData> {
  inFlight ??= api
    .get<ApiDashboard>('/dashboard')
    .then((d) => ({
      stats: {
        totalContracts: d.stats.total_contracts,
        activeContracts: d.stats.active_contracts,
        expiringIn30Days: d.stats.expiring_in_30_days,
        highRiskContracts: d.stats.high_risk_contracts,
        openRisks: d.stats.open_risks,
        portfolioValue: decimal(d.stats.portfolio_value) ?? 0,
      },
      riskDistribution: d.risk_distribution,
      contractsByType: d.contracts_by_type,
      expiryTimeline: d.expiry_timeline.map((e) => ({ ...e, label: monthLabel(e.month) })),
      upcomingDeadlines: d.upcoming_deadlines.map((r) => ({ ...toReminder(r), contractTitle: r.contract_title })),
      needsAttention: d.needs_attention.map(toContract),
      recentActivity: d.recent_activity.map(toActivity).filter((a): a is Activity => a !== null),
    }))
    .finally(() => {
      inFlight = null
    })
  return inFlight
}
