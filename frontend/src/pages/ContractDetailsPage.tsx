import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { AlertTriangle, Check, FileQuestion, Loader2 } from 'lucide-react'
import { Button, Card, EmptyState, Modal, Skeleton, Tabs } from '@/components/ui'
import { ClausesTab } from '@/components/contract-details/ClausesTab'
import { DetailsHeader } from '@/components/contract-details/DetailsHeader'
import { DocumentPreviewModal } from '@/components/contract-details/DocumentPreviewModal'
import { DocumentsTab } from '@/components/contract-details/DocumentsTab'
import { EditContractModal } from '@/components/contract-details/EditContractModal'
import { OverviewTab } from '@/components/contract-details/OverviewTab'
import { ReminderFormModal } from '@/components/reminders/ReminderFormModal'
import { RisksTab } from '@/components/contract-details/RisksTab'
import { TimelineTab } from '@/components/contract-details/TimelineTab'
import type { TimelineEvent } from '@/lib/timeline'
import { errorMessage } from '@/hooks/useAsync'
import { useContractDetails } from '@/hooks/useContractDetails'
import { cn } from '@/lib/utils'
import { archiveContracts, deleteContracts, restoreContract, toggleFavorite } from '@/services/contracts'
import { analysedDocument, explainClauseAgain, saveClauseExplanation, updateContract, updateRiskStatus, verifyEntity, type ContractPatch } from '@/services/contractDetails'
import { reprocessDocument } from '@/services/documents'
import { createReminder, type ReminderInput } from '@/services/reminders'
import type { Clause, ContractDetails, ContractDocument, RiskReviewStatus } from '@/types'

type TabValue = 'overview' | 'clauses' | 'risks' | 'documents' | 'timeline'
const TABS: TabValue[] = ['overview', 'clauses', 'risks', 'documents', 'timeline']

function DetailsSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading contract">
      <Skeleton className="mb-3 h-4 w-48" />
      <Skeleton className="h-8 w-2/3" />
      <div className="mt-3 flex gap-2">
        <Skeleton className="h-6 w-20 rounded-full" />
        <Skeleton className="h-6 w-24 rounded-full" />
      </div>
      <Skeleton className="mt-8 h-10 w-full" />
      <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
        <Skeleton className="h-64 rounded-2xl xl:col-span-2" />
        <Skeleton className="h-64 rounded-2xl" />
      </div>
    </div>
  )
}

const STAGES: { status: ContractDocument['status']; label: string }[] = [
  { status: 'uploaded', label: 'Uploaded' },
  { status: 'extracting', label: 'Extracting text' },
  { status: 'chunking', label: 'Splitting into passages' },
  { status: 'embedding', label: 'Indexing for search' },
  { status: 'analyzing', label: 'AI analysis' },
]

/** Shown while a freshly uploaded contract is still being analysed (FR-2.4): the document's real stage, from the API. */
function ProcessingCard({ document: doc }: { document: ContractDocument | null }) {
  const current = Math.max(0, STAGES.findIndex((s) => s.status === doc?.status))
  return (
    <Card className="p-6">
      <div className="flex items-center gap-3">
        <Loader2 className="size-5 animate-spin text-primary" aria-hidden />
        <div>
          <h2 className="font-semibold">Analysing this contract…</h2>
          <p className="text-sm text-fg-muted">This usually takes about a minute. You can leave this page — we'll keep working.</p>
        </div>
      </div>
      <ol className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-5">
        {STAGES.map((s, i) => (
          <li key={s.status} className="flex items-center gap-2 sm:flex-col sm:items-start">
            <span
              className={cn(
                'flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold',
                i < current ? 'bg-success text-white' : i === current ? 'bg-primary text-primary-fg' : 'bg-surface-muted text-fg-subtle',
              )}
            >
              {i < current ? <Check className="size-3.5" aria-hidden /> : i + 1}
            </span>
            <span className={cn('text-sm', i <= current ? 'text-fg' : 'text-fg-subtle')}>
              {s.label}
              {i === current && <span className="sr-only"> (in progress)</span>}
            </span>
          </li>
        ))}
      </ol>
    </Card>
  )
}

export function ContractDetailsPage() {
  const params = useParams()
  const id = Number(params.id)
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const { state, patch, reload } = useContractDetails(Number.isInteger(id) ? id : -1)

  const tabParam = searchParams.get('tab') as TabValue | null
  const tab: TabValue = tabParam && TABS.includes(tabParam) ? tabParam : 'overview'
  const setTab = (t: TabValue) =>
    setSearchParams((p) => {
      const next = new URLSearchParams(p)
      if (t === 'overview') next.delete('tab')
      else next.set('tab', t)
      return next
    })

  // Tab title = contract name (or a loading / not-found title).
  const pageTitle = state.status === 'ready' ? state.data.contract.title : state.status === 'not_found' ? 'Contract not found' : 'Contract'
  useEffect(() => {
    document.title = `${pageTitle} · ClauseWise`
  }, [pageTitle])

  const [editOpen, setEditOpen] = useState(false)
  const [preview, setPreview] = useState<{ docId: number; page: number } | null>(null)
  const [reminder, setReminder] = useState<{ draft: ReminderInput; key: number } | null>(null)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)

  // While the contract is being analysed, look again every 3 s; the full analysis appears when it's done.
  const isProcessing = state.status === 'ready' && state.data.contract.status === 'processing'
  useEffect(() => {
    if (!isProcessing) return
    const timer = setInterval(reload, 3000)
    return () => clearInterval(timer)
  }, [isProcessing, reload])

  if (state.status === 'loading') return <DetailsSkeleton />

  if (state.status === 'not_found') {
    return (
      <Card>
        <EmptyState
          icon={<FileQuestion />}
          title="Contract not found"
          description="It may have been deleted, or the link is wrong."
          action={
            <Link to="/contracts">
              <Button variant="outline">Back to all contracts</Button>
            </Link>
          }
        />
      </Card>
    )
  }

  if (state.status === 'error') {
    return (
      <Card>
        <EmptyState icon={<AlertTriangle />} title="Couldn't load this contract" description={state.message} action={<Button variant="outline" onClick={reload}>Try again</Button>} />
      </Card>
    )
  }

  const data: ContractDetails = state.data
  const c = data.contract
  const processing = c.status === 'processing'
  const failed = c.status === 'draft'
  // "p. 3" chips open the document the analysis came from (the newest finished version).
  const sourceDoc = analysedDocument(data)

  // ---------- actions ----------
  const openPage = (page: number) => sourceDoc && setPreview({ docId: sourceDoc.id, page })

  const openReminder = (event?: TimelineEvent) =>
    setReminder({
      key: Date.now(), // new key = fresh form state every time it opens
      draft: event
        ? { title: event.title, dueDate: event.date, reminderType: event.reminderType, priority: event.kind === 'notice' || event.kind === 'expiry' ? 'high' : 'medium', contractId: c.id }
        : { title: '', dueDate: '', reminderType: 'custom', priority: 'medium', contractId: c.id },
    })

  /**
   * Every change below follows the same rule: if the server call fails, show why and
   * put the screen back the way it was (`undo`), so the page never shows a change that wasn't saved.
   */
  const attempt = async (action: () => Promise<void>, undo?: () => void) => {
    try {
      await action()
    } catch (e) {
      undo?.()
      toast.error(errorMessage(e))
    }
  }

  const onToggleFavorite = () => {
    const was = c.isFavorite
    patch((d) => ({ ...d, contract: { ...d.contract, isFavorite: !was } })) // optimistic
    return attempt(
      async () => {
        const now = await toggleFavorite(c.id)
        toast.success(now ? 'Added to favourites' : 'Removed from favourites')
      },
      () => patch((d) => ({ ...d, contract: { ...d.contract, isFavorite: was } })),
    )
  }

  const onSaveEdit = async (changes: ContractPatch) => {
    try {
      await updateContract(c.id, changes)
    } catch (e) {
      toast.error(errorMessage(e)) // the form stays open with the user's edits
      return
    }
    setEditOpen(false)
    toast.success('Contract updated')
    reload() // refetch: entities, timeline and status all depend on the edited values
  }

  const onVerify = (entityId: number) => {
    const setVerified = (v: boolean) => patch((d) => ({ ...d, entities: d.entities.map((e) => (e.id === entityId ? { ...e, userVerified: v } : e)) }))
    const was = data.entities.find((e) => e.id === entityId)?.userVerified ?? false
    setVerified(true) // optimistic
    return attempt(
      async () => {
        await verifyEntity(entityId)
        toast.success('Marked as correct')
      },
      () => setVerified(was),
    )
  }

  const onRiskStatus = (riskId: number, status: RiskReviewStatus) => {
    const setStatus = (s: RiskReviewStatus) => patch((d) => ({ ...d, risks: d.risks.map((r) => (r.id === riskId ? { ...r, reviewStatus: s } : r)) }))
    const was = data.risks.find((r) => r.id === riskId)?.reviewStatus ?? 'open'
    setStatus(status) // optimistic
    return attempt(
      async () => {
        const open = await updateRiskStatus(riskId, status)
        patch((d) => ({ ...d, contract: { ...d.contract, openRisks: open } }))
        toast.success(status === 'open' ? 'Risk reopened' : `Risk marked ${status}`)
      },
      () => setStatus(was),
    )
  }

  const replaceClause = (updated: Clause) => patch((d) => ({ ...d, clauses: d.clauses.map((x) => (x.id === updated.id ? updated : x)) }))

  const onExplainAgain = async (clauseId: number) => {
    try {
      replaceClause(await explainClauseAgain(clauseId))
      toast.success('New explanation written — check it against the clause')
    } catch (e) {
      // e.g. EXPLANATION_FAILED: the AI's text had a number that isn't in the clause, so it wasn't kept.
      toast.error(errorMessage(e), { duration: 6000 })
    }
  }

  const onSaveExplanation = async (clauseId: number, text: string) => {
    try {
      replaceClause(await saveClauseExplanation(clauseId, text))
      toast.success('Your explanation was saved')
    } catch (e) {
      toast.error(errorMessage(e))
      throw e // keep the editor open with the text
    }
  }

  const onRetryProcessing = () =>
    attempt(async () => {
      if (!sourceDoc) return
      await reprocessDocument(sourceDoc.id)
      reload()
      toast.success('Processing again')
    })

  const onCreateReminder = async (draft: ReminderInput) => {
    let created
    try {
      created = await createReminder({ ...draft, contractId: c.id })
    } catch (e) {
      toast.error(errorMessage(e)) // the form stays open, ready to retry
      return
    }
    patch((d) => ({ ...d, reminders: [...d.reminders, created] }))
    setReminder(null)
    toast.success('Reminder created')
  }

  const onArchive = () =>
    attempt(async () => {
      await archiveContracts([c.id])
      patch((d) => ({ ...d, contract: { ...d.contract, status: 'archived' } }))
      toast.success('Contract archived')
    })

  const onRestore = () =>
    attempt(async () => {
      await restoreContract(c.id)
      reload()
      toast.success('Contract restored')
    })

  const onDelete = async () => {
    setDeleting(true)
    try {
      await deleteContracts([c.id])
    } catch (e) {
      toast.error(errorMessage(e)) // the confirm dialog stays open
      setDeleting(false)
      return
    }
    toast.success('Contract deleted')
    navigate('/contracts', { replace: true }) // replace: Back shouldn't return to a deleted contract
  }

  const openRiskCount = data.risks.filter((r) => r.reviewStatus === 'open').length
  const previewDoc = preview ? (data.documents.find((d) => d.id === preview.docId) ?? null) : null

  return (
    <>
      <DetailsHeader
        contract={c}
        onToggleFavorite={onToggleFavorite}
        onEdit={() => setEditOpen(true)}
        onAddReminder={() => openReminder()}
        onArchive={onArchive}
        onRestore={onRestore}
        onDelete={() => setConfirmDelete(true)}
      />

      {c.status === 'archived' && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-surface-muted px-4 py-3 text-sm">
          <span>This contract is archived. It's hidden from the dashboard and lists.</span>
          <Button size="sm" variant="outline" onClick={onRestore}>
            Restore
          </Button>
        </div>
      )}

      {processing || failed ? (
        <div className="space-y-4">
          {processing ? (
            <ProcessingCard document={data.documents.find((d) => !['completed', 'failed'].includes(d.status)) ?? sourceDoc} />
          ) : (
            <Card className="flex flex-col gap-3 border-danger/30 p-6 sm:flex-row sm:items-center">
              <AlertTriangle className="size-5 shrink-0 text-danger-soft-fg" aria-hidden />
              <div className="flex-1">
                <h2 className="font-semibold">We couldn't analyse this document</h2>
                <p className="text-sm text-fg-muted">
                  The text couldn't be read (it may be an image-only or damaged PDF). Try again, or export it again from the original app and upload the new file.
                </p>
              </div>
              <Button variant="outline" onClick={onRetryProcessing}>
                Try again
              </Button>
              <Link to="/documents?status=failed">
                <Button variant="ghost">See why</Button>
              </Link>
            </Card>
          )}
          <DocumentsTab data={data} onPreview={(docId) => setPreview({ docId, page: 1 })} />
        </div>
      ) : (
        <>
          <Tabs
            className="mb-5"
            value={tab}
            onChange={(v) => setTab(v as TabValue)}
            tabs={[
              { value: 'overview', label: 'Overview' },
              { value: 'clauses', label: 'Clauses', count: data.clauses.length },
              { value: 'risks', label: 'Risks', count: openRiskCount },
              { value: 'documents', label: 'Documents', count: data.documents.length },
              { value: 'timeline', label: 'Timeline' },
            ]}
          />
          {tab === 'overview' && (
            <OverviewTab data={data} onOpenPage={openPage} onVerifyEntity={onVerify} onAddReminder={() => openReminder()} onGoToRisks={() => setTab('risks')} />
          )}
          {tab === 'clauses' && (
            <ClausesTab data={data} onOpenPage={openPage} onGoToRisks={() => setTab('risks')} onExplainAgain={onExplainAgain} onSaveExplanation={onSaveExplanation} />
          )}
          {tab === 'risks' && <RisksTab data={data} onOpenPage={openPage} onChangeStatus={onRiskStatus} />}
          {tab === 'documents' && <DocumentsTab data={data} onPreview={(docId) => setPreview({ docId, page: 1 })} />}
          {tab === 'timeline' && <TimelineTab data={data} onRemind={openReminder} />}
        </>
      )}

      {/* Modals. `key` remounts each form so it starts from fresh values every time. */}
      <EditContractModal key={`edit-${c.id}-${editOpen}`} contract={c} open={editOpen} onClose={() => setEditOpen(false)} onSave={onSaveEdit} />
      <DocumentPreviewModal document={previewDoc} page={preview?.page ?? 1} onPageChange={(page) => setPreview((p) => p && { ...p, page })} onClose={() => setPreview(null)} />
      {reminder && <ReminderFormModal key={reminder.key} open mode="create" initial={reminder.draft} onClose={() => setReminder(null)} onSubmit={onCreateReminder} />}
      <Modal
        open={confirmDelete}
        onClose={() => !deleting && setConfirmDelete(false)}
        size="sm"
        title="Delete this contract?"
        description={`"${c.title}" and its documents, AI analysis and reminders will be removed permanently. This cannot be undone.`}
        footer={
          <>
            <Button variant="outline" onClick={() => setConfirmDelete(false)} disabled={deleting}>
              Cancel
            </Button>
            <Button variant="danger" loading={deleting} onClick={onDelete}>
              Delete permanently
            </Button>
          </>
        }
      />
    </>
  )
}
