import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { FileBarChart, FileText, LayoutDashboard, Loader2, Trash2 } from 'lucide-react'
import { Badge, Button, Card, CardContent, CardHeader, Checkbox, EmptyState, LoadError, Modal, PageHeader, RiskBadge, Select, Skeleton } from '@/components/ui'
import { errorMessage, useAsync } from '@/hooks/useAsync'
import { formatRelativeTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import { ALL_SECTIONS, deleteReport, generateReport, listReportableContracts, listReports, type ReportSummary } from '@/services/reports'
import type { ReportKind, ReportSection } from '@/types'

const sectionLabels: Record<ReportSection, string> = {
  summary: 'Summary',
  key_terms: 'Key terms',
  risks: 'Potential risks',
  clauses: 'Key clauses in plain English',
  payments_dates: 'Payments and key dates',
}

export function ReportsPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const contracts = useAsync(listReportableContracts).data ?? []
  // /reports?contract=101 (from "Generate report" on a contract) pre-selects that contract.
  const linked = contracts.find((c) => c.id === Number(params.get('contract')))

  const [kind, setKind] = useState<ReportKind>('contract')
  // Your pick wins; until you pick, the contract from the link (or the first one) — the list loads from the API.
  const [picked, setContractId] = useState<number | null>(null)
  const contractId = picked ?? linked?.id ?? contracts[0]?.id ?? null
  const [sections, setSections] = useState<ReportSection[]>(ALL_SECTIONS)
  const [progress, setProgress] = useState<{ step: string; pct: number } | null>(null)

  const { data: reports, setData: setReports, error, retry } = useAsync(listReports)
  const [pendingDelete, setPendingDelete] = useState<ReportSummary | null>(null)
  const [deleting, setDeleting] = useState(false)

  const canGenerate = !progress && (kind === 'portfolio' || (contractId !== null && sections.length > 0))

  const generate = async () => {
    if (!canGenerate) return
    try {
      const report = await generateReport({ kind, contractId: kind === 'contract' ? contractId : null, sections }, (step, pct) => setProgress({ step, pct }))
      toast.success('Report ready')
      navigate(`/reports/${report.id}`)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Could not generate the report.')
      setProgress(null)
    }
  }

  const confirmDelete = async () => {
    if (!pendingDelete) return
    setDeleting(true)
    try {
      await deleteReport(pendingDelete.id)
    } catch (e) {
      toast.error(errorMessage(e)) // the dialog stays open so the user can retry or cancel
      return
    } finally {
      setDeleting(false)
    }
    setReports((rs) => rs && rs.filter((r) => r.id !== pendingDelete.id))
    setPendingDelete(null)
    toast.success('Report deleted')
  }

  const toggleSection = (s: ReportSection) => setSections((cur) => (cur.includes(s) ? cur.filter((x) => x !== s) : ALL_SECTIONS.filter((x) => x === s || cur.includes(x))))

  return (
    <>
      <PageHeader title="Reports" description="Create a shareable summary of one contract or your whole portfolio, then save it as a PDF." />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
        {/* Generator */}
        <Card className="h-fit xl:col-span-2">
          <CardHeader title="New report" />
          <CardContent className="space-y-5 pt-4">
            <div role="radiogroup" aria-label="Report type" className="grid grid-cols-2 gap-2">
              {(
                [
                  ['contract', 'One contract', 'Summary, terms, risks, clauses', FileText],
                  ['portfolio', 'Portfolio', 'All contracts at a glance', LayoutDashboard],
                ] as const
              ).map(([value, label, hint, Icon]) => (
                <button
                  key={value}
                  role="radio"
                  aria-checked={kind === value}
                  disabled={!!progress}
                  onClick={() => setKind(value)}
                  className={cn('cursor-pointer rounded-xl border p-3 text-left transition-colors disabled:cursor-not-allowed', kind === value ? 'border-primary bg-primary-soft/50' : 'border-border hover:bg-surface-muted')}
                >
                  <Icon className="mb-2 size-5 text-primary" aria-hidden />
                  <p className="text-sm font-medium">{label}</p>
                  <p className="text-xs text-fg-muted">{hint}</p>
                </button>
              ))}
            </div>

            {kind === 'contract' && (
              <>
                <Select
                  label="Contract"
                  value={contractId === null ? '' : String(contractId)}
                  onChange={(e) => setContractId(Number(e.target.value))}
                  disabled={!!progress}
                  options={contracts.map((c) => ({ value: String(c.id), label: c.title }))}
                />
                <fieldset>
                  <legend className="mb-2 text-sm font-medium">Include</legend>
                  <div className="space-y-2">
                    {ALL_SECTIONS.map((s) => (
                      <label key={s} className="flex cursor-pointer items-center gap-2.5 text-sm">
                        <Checkbox checked={sections.includes(s)} onChange={() => toggleSection(s)} disabled={!!progress} />
                        {sectionLabels[s]}
                      </label>
                    ))}
                  </div>
                  {sections.length === 0 && <p className="mt-2 text-xs text-danger-soft-fg">Choose at least one section.</p>}
                </fieldset>
              </>
            )}

            {progress ? (
              <div aria-live="polite">
                <div className="mb-1.5 flex items-center gap-2 text-sm text-fg-muted">
                  <Loader2 className="size-4 animate-spin text-primary" aria-hidden /> {progress.step}…
                </div>
                <div className="h-1.5 rounded-full bg-surface-muted" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress.pct} aria-label="Report progress">
                  <div className="h-1.5 rounded-full bg-primary transition-[width] duration-500" style={{ width: `${Math.max(8, progress.pct)}%` }} />
                </div>
              </div>
            ) : (
              <Button className="w-full" leftIcon={<FileBarChart className="size-4" />} onClick={generate} disabled={!canGenerate}>
                Generate report
              </Button>
            )}
          </CardContent>
        </Card>

        {/* Saved reports */}
        <div className="xl:col-span-3">
          <h2 className="mb-3 text-sm font-semibold">Saved reports</h2>
          {reports === null && error ? (
            <LoadError title="Couldn't load your reports" message={error} onRetry={retry} />
          ) : reports === null ? (
            <div className="space-y-2" aria-busy="true" aria-label="Loading reports">
              {[0, 1, 2].map((i) => <Skeleton key={i} className="h-16 rounded-xl" />)}
            </div>
          ) : reports.length === 0 ? (
            <Card>
              <EmptyState icon={<FileBarChart />} title="No reports yet" description="Generate your first report on the left." />
            </Card>
          ) : (
            <ul className="divide-y divide-border rounded-2xl border border-border bg-surface shadow-card">
              {reports.map((r) => (
                <li key={r.id} className="flex items-center gap-3 px-4 py-3">
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary-soft text-primary-soft-fg">
                    {r.kind === 'contract' ? <FileText className="size-4" aria-hidden /> : <LayoutDashboard className="size-4" aria-hidden />}
                  </span>
                  <Link to={`/reports/${r.id}`} className="min-w-0 flex-1 group">
                    <p className="truncate text-sm font-medium group-hover:text-primary">{r.title}</p>
                    <p className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-fg-muted">
                      <Badge>{r.kind === 'contract' ? 'Contract' : 'Portfolio'}</Badge>
                      {r.riskLevel && <RiskBadge level={r.riskLevel} short />}
                      <span>{formatRelativeTime(r.generatedAt)}</span>
                    </p>
                  </Link>
                  <button onClick={() => setPendingDelete(r)} aria-label={`Delete report ${r.title}`} className="flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-lg text-fg-subtle hover:bg-danger-soft hover:text-danger-soft-fg">
                    <Trash2 className="size-4" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <Modal
        open={pendingDelete !== null}
        onClose={() => !deleting && setPendingDelete(null)}
        size="sm"
        title="Delete this report?"
        description={`“${pendingDelete?.title}” will be deleted. You can generate a new one at any time; your ${pendingDelete?.kind === 'portfolio' ? 'contracts aren’t' : 'contract isn’t'} affected.`}
        footer={
          <>
            <Button variant="outline" onClick={() => setPendingDelete(null)} disabled={deleting}>Cancel</Button>
            <Button variant="danger" loading={deleting} onClick={confirmDelete}>Delete report</Button>
          </>
        }
      />
    </>
  )
}
