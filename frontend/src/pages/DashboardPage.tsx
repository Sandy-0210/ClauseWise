import { Link } from 'react-router-dom'
import toast from 'react-hot-toast'
import { AlertTriangle, Bot, CalendarClock, FileText, IndianRupee, RotateCw, ShieldAlert, Sparkles, Upload } from 'lucide-react'
import { Button, Card, CardContent, CardHeader, EmptyState, PageHeader, Skeleton } from '@/components/ui'
import { ContractsByType } from '@/components/dashboard/ContractsByType'
import { ExpiryTimeline } from '@/components/dashboard/ExpiryTimeline'
import { NeedsAttention } from '@/components/dashboard/NeedsAttention'
import { RecentActivity } from '@/components/dashboard/RecentActivity'
import { RiskDistribution } from '@/components/dashboard/RiskDistribution'
import { StatCard } from '@/components/dashboard/StatCard'
import { UpcomingDeadlines } from '@/components/dashboard/UpcomingDeadlines'
import { useDashboard } from '@/hooks/useDashboard'
import { daysUntil, formatCompactINR } from '@/lib/format'
import { useCurrentUser } from '@/hooks/useCurrentUser'
import type { DashboardData } from '@/services/dashboard'
import { completeReminder } from '@/services/reminders'

function greeting() {
  const h = new Date().getHours()
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'
}

const viewAll = (to: string, label = 'View all') => (
  <Link to={to} className="text-sm font-medium text-primary hover:underline">
    {label}
  </Link>
)

/** Plain-English summary of what needs doing — the first thing the user reads. */
function AttentionBanner({ data }: { data: DashboardData }) {
  const overdue = data.upcomingDeadlines.filter((r) => daysUntil(r.dueDate) < 0)
  const thisWeek = data.upcomingDeadlines.filter((r) => daysUntil(r.dueDate) >= 0 && daysUntil(r.dueDate) <= 7)
  const critical = data.riskDistribution.find((r) => r.level === 'critical')?.count ?? 0
  if (overdue.length === 0 && thisWeek.length === 0 && critical === 0) return null

  const parts: string[] = []
  if (overdue.length) parts.push(`${overdue.length} overdue deadline${overdue.length > 1 ? 's' : ''} ("${overdue[0]!.title}")`)
  if (thisWeek.length) parts.push(`${thisWeek.length} due this week`)
  if (critical) parts.push(`${critical} contract${critical > 1 ? 's' : ''} with critical risk`)

  return (
    <div className="mb-6 flex flex-col gap-3 rounded-2xl border border-warning/30 bg-warning-soft p-4 sm:flex-row sm:items-center">
      <AlertTriangle className="size-5 shrink-0 text-warning-soft-fg" aria-hidden />
      <p className="flex-1 text-sm text-fg">
        <span className="font-semibold">Needs your attention: </span>
        {parts.join(' · ')}.
      </p>
      <Link to="/reminders" className="shrink-0">
        <Button size="sm" variant="outline">Review deadlines</Button>
      </Link>
    </div>
  )
}

function DashboardSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading dashboard">
      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-[134px] rounded-2xl" />
        ))}
      </div>
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Skeleton className="h-80 rounded-2xl lg:col-span-2" />
        <Skeleton className="h-80 rounded-2xl" />
      </div>
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Skeleton className="h-96 rounded-2xl lg:col-span-2" />
        <Skeleton className="h-96 rounded-2xl" />
      </div>
    </div>
  )
}

export function DashboardPage() {
  const { data, setData, loading, error, reload } = useDashboard()
  const firstName = useCurrentUser().fullName.split(' ')[0]

  const handleComplete = async (id: number) => {
    const item = data?.upcomingDeadlines.find((r) => r.id === id)
    await completeReminder(id)
    // Update the screen immediately instead of reloading everything.
    setData((d) => (d ? { ...d, upcomingDeadlines: d.upcomingDeadlines.filter((r) => r.id !== id) } : d))
    toast.success(`Done: ${item?.title ?? 'reminder'}`)
  }

  return (
    <>
      <PageHeader
        title={`${greeting()}, ${firstName}`}
        description="Here's what is happening across your contracts."
        actions={
          <>
            <Link to="/assistant">
              <Button variant="outline" leftIcon={<Bot className="size-4" />}>Ask AI</Button>
            </Link>
            <Link to="/upload">
              <Button leftIcon={<Upload className="size-4" />}>Upload contract</Button>
            </Link>
          </>
        }
      />

      {loading && !data ? (
        <DashboardSkeleton />
      ) : error || !data ? (
        <Card>
          <EmptyState
            icon={<AlertTriangle />}
            title="Couldn't load your dashboard"
            description={error ?? 'Something went wrong.'}
            action={<Button variant="outline" leftIcon={<RotateCw className="size-4" />} onClick={reload}>Try again</Button>}
          />
        </Card>
      ) : (
        <>
          <AttentionBanner data={data} />

          {/* KPI row: 2×2 on phones and tablets, 4 across on wide screens. */}
          <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
            <StatCard
              label="Total contracts"
              value={data.stats.totalContracts}
              detail={`${data.stats.activeContracts} active`}
              icon={<FileText />}
              to="/contracts"
            />
            <StatCard
              label="Expiring in 30 days"
              value={data.stats.expiringIn30Days}
              detail="Renew, renegotiate, or give notice"
              icon={<CalendarClock />}
              tone="warning"
              to="/contracts?status=expiring_soon"
            />
            <StatCard
              label="High-risk contracts"
              value={data.stats.highRiskContracts}
              detail={`${data.stats.openRisks} open risks to review`}
              icon={<ShieldAlert />}
              tone="danger"
              to="/risk-analysis"
            />
            <StatCard
              label="Portfolio value"
              value={formatCompactINR(data.stats.portfolioValue)}
              detail="Across contracts that are still in force"
              icon={<IndianRupee />}
              tone="success"
              to="/reports"
            />
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader title="Upcoming expiries" description="Contracts ending in each of the next 12 months" action={viewAll('/contracts', 'All contracts')} />
              <CardContent className="pt-4">
                <ExpiryTimeline data={data.expiryTimeline} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader title="Risk overview" description="AI-assessed risk level per contract" action={viewAll('/risk-analysis', 'Details')} />
              <CardContent className="pt-4">
                <RiskDistribution data={data.riskDistribution} />
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader
                title="Upcoming deadlines"
                description="Overdue and due in the next 30 days"
                action={viewAll('/reminders')}
              />
              <CardContent className="pt-3 pb-2">
                <UpcomingDeadlines items={data.upcomingDeadlines} onComplete={handleComplete} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader title="Contracts by type" action={viewAll('/contracts')} />
              <CardContent className="pt-4">
                <ContractsByType data={data.contractsByType} />
              </CardContent>
            </Card>
          </div>

          {/* The table needs room for 5 columns, so this row only splits on extra-wide screens. */}
          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <CardHeader title="Needs attention" description="Highest AI risk scores" action={viewAll('/risk-analysis')} />
              <CardContent className="pt-4 pb-2">
                <NeedsAttention contracts={data.needsAttention} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader title="Recent activity" />
              <CardContent className="pt-4">
                <RecentActivity items={data.recentActivity} />
              </CardContent>
            </Card>
          </div>

          <p className="mt-6 flex items-center justify-center gap-1.5 text-center text-xs text-fg-subtle">
            <Sparkles className="size-3.5" aria-hidden />
            Risk levels and dates are extracted by AI and may contain mistakes. This is not legal advice.
          </p>
        </>
      )}
    </>
  )
}
