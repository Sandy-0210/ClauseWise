import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { ArrowLeft, FileQuestion, Printer, RefreshCw } from 'lucide-react'
import { Button, Card, EmptyState, LoadError, Skeleton } from '@/components/ui'
import { useAsync } from '@/hooks/useAsync'
import { ReportDocument } from '@/components/reports/ReportDocument'
import { generateReport, getReport } from '@/services/reports'

/**
 * Printing always uses the LIGHT theme: dark backgrounds waste ink and many browsers drop
 * background colours anyway, leaving light text on white paper. `beforeprint`/`afterprint` fire for
 * both our button and Ctrl/⌘+P.
 */
function usePrintInLightMode() {
  useEffect(() => {
    const html = document.documentElement
    let wasDark = false
    const before = () => {
      wasDark = html.classList.contains('dark')
      html.classList.remove('dark')
    }
    const after = () => {
      if (wasDark) html.classList.add('dark')
    }
    window.addEventListener('beforeprint', before)
    window.addEventListener('afterprint', after)
    return () => {
      window.removeEventListener('beforeprint', before)
      window.removeEventListener('afterprint', after)
    }
  }, [])
}

export function ReportViewPage() {
  const { reportId } = useParams()
  const id = Number(reportId)
  const navigate = useNavigate()
  // Remember which id the answer belongs to, so a stale report never shows after navigating to another one.
  const { data: result, error, retry } = useAsync(() => getReport(id).then((report) => ({ id, report })), [id])
  const [regenerating, setRegenerating] = useState(false)
  usePrintInLightMode()

  const loading = !result || result.id !== id
  const report = loading ? null : result.report

  useEffect(() => {
    if (report) document.title = `${report.title} · ClauseWise`
  }, [report])

  /** A report is a snapshot. "Regenerate" makes a NEW snapshot from today's data (the old one stays). */
  const regenerate = async () => {
    if (!report) return
    setRegenerating(true)
    try {
      const fresh = await generateReport({ kind: report.kind, contractId: report.contractId, sections: report.content.kind === 'contract' ? report.content.sections : [] })
      toast.success('New report generated from current data')
      navigate(`/reports/${fresh.id}`)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Could not regenerate the report.')
    } finally {
      setRegenerating(false)
    }
  }

  return (
    <>
      {/* Toolbar — hidden when printing. */}
      <div className="mx-auto mb-4 flex max-w-3xl flex-wrap items-center justify-between gap-2 print:hidden">
        <Link to="/reports" className="inline-flex items-center gap-1.5 text-sm text-fg-muted hover:text-fg">
          <ArrowLeft className="size-4" aria-hidden /> All reports
        </Link>
        {report && (
          <div className="flex gap-2">
            <Button variant="outline" size="sm" leftIcon={<RefreshCw className="size-3.5" />} loading={regenerating} onClick={regenerate}>
              Regenerate
            </Button>
            <Button size="sm" leftIcon={<Printer className="size-3.5" />} onClick={() => window.print()}>
              Save as PDF
            </Button>
          </div>
        )}
      </div>

      {loading && error ? (
        <LoadError className="mx-auto max-w-3xl" title="Couldn't load this report" message={error} onRetry={retry} />
      ) : loading ? (
        <div className="mx-auto max-w-3xl space-y-3" aria-busy="true" aria-label="Loading report">
          <Skeleton className="h-24 rounded-2xl" />
          <Skeleton className="h-96 rounded-2xl" />
        </div>
      ) : !report ? (
        <Card className="mx-auto max-w-3xl">
          <EmptyState
            icon={<FileQuestion />}
            title="Report not found"
            description="It may have been deleted."
            action={
              <Link to="/reports">
                <Button variant="outline">Back to reports</Button>
              </Link>
            }
          />
        </Card>
      ) : (
        <>
          <p className="mx-auto mb-3 max-w-3xl text-xs text-fg-subtle print:hidden">
            Tip: in the print dialog choose <span className="font-medium text-fg-muted">“Save as PDF”</span> as the destination.
          </p>
          <ReportDocument report={report} />
        </>
      )}
    </>
  )
}
