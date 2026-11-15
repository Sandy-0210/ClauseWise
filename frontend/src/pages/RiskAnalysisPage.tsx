import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { Bot, Download, Info, Search, ShieldCheck, X } from 'lucide-react'
import { Button, Card, CardContent, CardHeader, EmptyState, Input, LoadError, PageHeader, Pagination, Skeleton, Tabs } from '@/components/ui'
import { DocumentPreviewModal } from '@/components/contract-details/DocumentPreviewModal'
import { RiskCard } from '@/components/risk/RiskCard'
import { CategoryBars, RiskiestContracts, SeverityTiles } from '@/components/risk/RiskSummary'
import { errorMessage, useAsync } from '@/hooks/useAsync'
import { useDataVersion } from '@/hooks/useDataVersion'
import { useDebounce } from '@/hooks/useDebounce'
import { downloadCsv } from '@/lib/csv'
import { reviewStatusLabels, riskCategoryLabels } from '@/lib/labels'
import { getContractDetails, updateRiskStatus } from '@/services/contractDetails'
import { listPortfolioRisks, type PortfolioRisk } from '@/services/risks'
import type { ContractDocument, RiskCategory, RiskLevel, RiskReviewStatus } from '@/types'

type StatusTab = RiskReviewStatus | 'all'
const LEVELS: RiskLevel[] = ['critical', 'high', 'medium', 'low']
const CATEGORIES = Object.keys(riskCategoryLabels) as RiskCategory[]
const STATUSES: StatusTab[] = ['open', 'reviewed', 'accepted', 'dismissed', 'all']
const PAGE_SIZE = 8

const pick = <T extends string>(v: string | null, allowed: readonly T[], fallback: T): T => (allowed.includes(v as T) ? (v as T) : fallback)

export function RiskAnalysisPage() {
  const [params, setParams] = useSearchParams()
  // Filters live in the URL (the Dashboard links to ?level=critical).
  const level = pick<RiskLevel | 'all'>(params.get('level'), [...LEVELS, 'all'], 'all')
  const category = pick<RiskCategory | 'all'>(params.get('category'), [...CATEGORIES, 'all'], 'all')
  const status = pick<StatusTab>(params.get('status'), STATUSES, 'open')
  const query = params.get('q') ?? ''
  const page = Math.max(1, Number(params.get('page')) || 1)

  const setParam = (changes: Record<string, string | null>) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        for (const [k, v] of Object.entries(changes)) {
          if (v === null || v === '') next.delete(k)
          else next.set(k, v)
        }
        if (!('page' in changes)) next.delete('page')
        return next
      },
      { replace: 'q' in changes },
    )

  // Reload when risks change elsewhere (a contract page, an upload's analysis, an archived contract).
  const changes = useDataVersion(['risks'])
  const { data, setData, error, retry } = useAsync(listPortfolioRisks, [changes])
  const risks = data?.risks ?? null
  const contracts = data?.contracts ?? []
  const [preview, setPreview] = useState<{ doc: ContractDocument; page: number } | null>(null)

  const [text, setText] = useState(query)
  const debounced = useDebounce(text)
  const [syncedQuery, setSyncedQuery] = useState(query)
  if (query !== syncedQuery) {
    setSyncedQuery(query)
    setText(query)
  }
  useEffect(() => {
    if (debounced !== query) setParam({ q: debounced })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced])

  // ---------- derived data (each view ignores its OWN filter, so its numbers stay useful) ----------
  const q = query.trim().toLowerCase()
  const matchesSearch = (r: PortfolioRisk) => !q || `${r.title} ${r.explanation} ${r.contractTitle}`.toLowerCase().includes(q)
  const all = risks ?? []

  // A few dozen risks — plain calculations each render are cheaper and clearer than useMemo here.
  const severityCounts = { critical: 0, high: 0, medium: 0, low: 0 } as Record<RiskLevel, number>
  const categoryMap = new Map<RiskCategory, number>()
  for (const r of all) {
    if (r.reviewStatus !== 'open' || !matchesSearch(r)) continue
    if (category === 'all' || r.category === category) severityCounts[r.severity] += 1
    if (level === 'all' || r.severity === level) categoryMap.set(r.category, (categoryMap.get(r.category) ?? 0) + 1)
  }
  const categoryCounts = [...categoryMap].sort((a, b) => b[1] - a[1])

  const base = all.filter((r) => (level === 'all' || r.severity === level) && (category === 'all' || r.category === category) && matchesSearch(r))
  const statusCounts = Object.fromEntries(STATUSES.map((s) => [s, s === 'all' ? base.length : base.filter((r) => r.reviewStatus === s).length])) as Record<StatusTab, number>
  const filtered = base
    .filter((r) => status === 'all' || r.reviewStatus === status)
    .sort((a, b) => LEVELS.indexOf(a.severity) - LEVELS.indexOf(b.severity) || a.contractTitle.localeCompare(b.contractTitle))
  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const visible = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)

  const openTotal = all.filter((r) => r.reviewStatus === 'open').length
  const contractsWithOpen = new Set(all.filter((r) => r.reviewStatus === 'open').map((r) => r.contractId)).size
  const hasFilters = level !== 'all' || category !== 'all' || !!q

  // ---------- actions ----------
  const setStatus = async (risk: PortfolioRisk, next: RiskReviewStatus, silent = false) => {
    const previous = risk.reviewStatus
    // Optimistic: show the change now. Also keep the "open" counts in the riskiest-contracts list in step.
    const apply = (from: RiskReviewStatus, to: RiskReviewStatus) =>
      setData((d) =>
        d && {
          risks: d.risks.map((r) => (r.id === risk.id ? { ...r, reviewStatus: to } : r)),
          contracts: d.contracts.map((c) => (c.id === risk.contractId ? { ...c, openRisks: c.openRisks + (from === 'open' ? -1 : 0) + (to === 'open' ? 1 : 0) } : c)),
        },
      )
    apply(previous, next)
    try {
      await updateRiskStatus(risk.id, next)
    } catch (e) {
      apply(next, previous) // roll back
      toast.error(errorMessage(e))
      return
    }
    if (silent) return
    toast(
      (t) => (
        <span className="flex items-center gap-3">
          {next === 'open' ? 'Risk reopened' : `Marked ${reviewStatusLabels[next].toLowerCase()}`}
          {previous !== next && (
            <button
              className="cursor-pointer font-semibold text-primary hover:underline"
              onClick={() => {
                toast.dismiss(t.id)
                void setStatus({ ...risk, reviewStatus: next }, previous, true)
              }}
            >
              Undo
            </button>
          )}
        </span>
      ),
      { duration: 5000 },
    )
  }

  const openPage = async (risk: PortfolioRisk, pageNumber: number) => {
    const details = await getContractDetails(risk.contractId).catch(() => null)
    const doc = details?.documents.find((d) => d.id === risk.documentId) ?? details?.documents[0]
    if (doc) setPreview({ doc, page: pageNumber })
    else toast.error('That document is no longer available.')
  }

  const exportCsv = () => {
    downloadCsv(
      `clausewise-risks-${new Date().toISOString().slice(0, 10)}.csv`,
      ['Contract', 'Risk', 'Severity', 'Category', 'Status', 'Page', 'Explanation', 'What you can do'],
      filtered.map((r) => [r.contractTitle, r.title, r.severity, riskCategoryLabels[r.category], r.reviewStatus, r.pageNumber, r.explanation, r.recommendation]),
    )
    toast.success(`Exported ${filtered.length} risk${filtered.length === 1 ? '' : 's'}`)
  }

  return (
    <>
      <PageHeader
        title="Risk Analysis"
        description={risks ? `${openTotal} open risk${openTotal === 1 ? '' : 's'} across ${contractsWithOpen} contract${contractsWithOpen === 1 ? '' : 's'}.` : 'Potential risks across your portfolio.'}
        actions={
          <Button variant="outline" leftIcon={<Download className="size-4" />} onClick={exportCsv} disabled={filtered.length === 0}>
            Export CSV
          </Button>
        }
      />

      <div className="mb-6 flex gap-3 rounded-xl border border-info/30 bg-info-soft px-4 py-3 text-sm text-info-soft-fg">
        <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
        <p>These are potential risks spotted by AI — preliminary assistance, not legal advice. Review each one against the cited page, and consult a lawyer for important decisions.</p>
      </div>

      {risks === null && error ? (
        <LoadError title="Couldn't load risks" message={error} onRetry={retry} />
      ) : risks === null ? (
        <div aria-busy="true" aria-label="Loading risks" className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
            {LEVELS.map((l) => <Skeleton key={l} className="h-28 rounded-2xl" />)}
          </div>
          <Skeleton className="h-96 rounded-2xl" />
        </div>
      ) : (
        <>
          <SeverityTiles counts={severityCounts} active={level} onSelect={(l) => setParam({ level: l === 'all' ? null : l })} />

          <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
            <div className="min-w-0 space-y-4 xl:col-span-2">
              <Tabs
                value={status}
                onChange={(v) => setParam({ status: v === 'open' ? null : v })}
                tabs={STATUSES.map((s) => ({ value: s, label: s === 'all' ? 'All' : reviewStatusLabels[s], count: statusCounts[s] }))}
              />
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
                <div className="flex-1 sm:max-w-sm">
                  <Input value={text} onChange={(e) => setText(e.target.value)} placeholder="Search risks or contracts…" aria-label="Search risks" leftIcon={<Search />} />
                </div>
                {hasFilters && (
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    {level !== 'all' && (
                      <button onClick={() => setParam({ level: null })} className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-primary-soft px-2.5 py-1 text-xs font-medium text-primary-soft-fg">
                        Severity: {level} <X className="size-3" aria-label="Remove filter" />
                      </button>
                    )}
                    {category !== 'all' && (
                      <button onClick={() => setParam({ category: null })} className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-primary-soft px-2.5 py-1 text-xs font-medium text-primary-soft-fg">
                        {riskCategoryLabels[category]} <X className="size-3" aria-label="Remove filter" />
                      </button>
                    )}
                    <button
                      onClick={() => {
                        setText('')
                        setParam({ level: null, category: null, q: null })
                      }}
                      className="cursor-pointer text-xs font-medium text-fg-muted hover:text-fg hover:underline"
                    >
                      Clear all
                    </button>
                  </div>
                )}
              </div>

              {visible.length === 0 ? (
                <Card>
                  <EmptyState
                    icon={<ShieldCheck />}
                    title={status === 'open' && !hasFilters ? 'No open risks' : 'No risks match'}
                    description={status === 'open' && !hasFilters ? 'Everything has been reviewed. Nice work.' : 'Try another tab or remove a filter.'}
                  />
                </Card>
              ) : (
                <div className="space-y-3">
                  {visible.map((r) => (
                    <RiskCard
                      key={`${r.contractId}-${r.id}`}
                      risk={r}
                      clauseTitle={r.clauseTitle}
                      contract={{ id: r.contractId, title: r.contractTitle }}
                      onOpenPage={(p) => openPage(r, p)}
                      onChangeStatus={(s) => setStatus(r, s)}
                      footer={
                        <Link
                          to={`/assistant?contract=${r.contractId}&q=${encodeURIComponent(r.clauseTitle ? `Explain the "${r.clauseTitle}" clause and what it means for me` : 'What are the risks in this contract?')}`}
                          className="inline-flex items-center gap-1 text-fg-muted hover:text-primary"
                        >
                          <Bot className="size-3.5" aria-hidden /> Ask AI about this
                        </Link>
                      }
                    />
                  ))}
                </div>
              )}
              {filtered.length > PAGE_SIZE && (
                <Pagination page={safePage} totalPages={totalPages} total={filtered.length} pageSize={PAGE_SIZE} noun="risks" onPageChange={(p) => setParam({ page: String(p) })} />
              )}
            </div>

            <div className="space-y-4">
              <Card>
                <CardHeader title="Open risks by category" description={level === 'all' ? 'Click a category to filter' : `Only ${level} risks`} />
                <CardContent className="pt-4">
                  <CategoryBars counts={categoryCounts} active={category} onSelect={(c) => setParam({ category: c === 'all' ? null : c })} />
                </CardContent>
              </Card>
              <Card>
                <CardHeader title="Riskiest contracts" description="By AI risk score (0–100)" />
                <CardContent className="pt-4">
                  <RiskiestContracts contracts={contracts.slice(0, 6)} />
                </CardContent>
              </Card>
            </div>
          </div>
        </>
      )}

      <DocumentPreviewModal document={preview?.doc ?? null} page={preview?.page ?? 1} onPageChange={(p) => setPreview((s) => s && { ...s, page: p })} onClose={() => setPreview(null)} />
    </>
  )
}
