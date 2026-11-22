import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { FileSearch, FileStack, Search, Upload } from 'lucide-react'
import { Button, Card, EmptyState, Input, Modal, PageHeader, Pagination, Select, Skeleton, Tabs } from '@/components/ui'
import { DocumentPreviewModal } from '@/components/contract-details/DocumentPreviewModal'
import { DocumentCards, DocumentTable } from '@/components/documents/DocumentList'
import { DocumentStats } from '@/components/documents/DocumentStats'
import { errorMessage } from '@/hooks/useAsync'
import { useDataVersion } from '@/hooks/useDataVersion'
import { useDebounce } from '@/hooks/useDebounce'
import { deleteDocument, LastDocumentError, listDocuments, reprocessDocument, type DocumentRow, type DocumentRowStatus } from '@/services/documents'
import type { ContractDocument } from '@/types'

type Tab = 'all' | DocumentRowStatus
type Sort = 'newest' | 'oldest' | 'name' | 'size' | 'pages'

const PAGE_SIZE = 10
const POLL_MS = 2000

const sortOptions: { value: Sort; label: string }[] = [
  { value: 'newest', label: 'Newest first' },
  { value: 'oldest', label: 'Oldest first' },
  { value: 'name', label: 'Name: A–Z' },
  { value: 'size', label: 'Largest first' },
  { value: 'pages', label: 'Most pages' },
]

const compare: Record<Sort, (a: DocumentRow, b: DocumentRow) => number> = {
  newest: (a, b) => b.uploadedAt.localeCompare(a.uploadedAt) || b.id - a.id,
  oldest: (a, b) => a.uploadedAt.localeCompare(b.uploadedAt) || a.id - b.id,
  name: (a, b) => a.originalFilename.localeCompare(b.originalFilename),
  size: (a, b) => b.fileSizeBytes - a.fileSizeBytes,
  pages: (a, b) => b.pageCount - a.pageCount,
}

export function DocumentsPage() {
  const [params, setParams] = useSearchParams()
  const tab = (['all', 'completed', 'processing', 'failed'] as Tab[]).find((t) => t === params.get('status')) ?? 'all'
  const sort = sortOptions.find((o) => o.value === params.get('sort'))?.value ?? 'newest'
  const query = params.get('q') ?? ''
  const page = Math.max(1, Number(params.get('page')) || 1)

  /** Update URL params; any change except paging returns to page 1. */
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

  const [rows, setRows] = useState<DocumentRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [preview, setPreview] = useState<{ doc: ContractDocument; page: number } | null>(null)
  const [pendingDelete, setPendingDelete] = useState<DocumentRow | null>(null)
  const [deleting, setDeleting] = useState(false)

  // Search box: instant typing, debounced URL update (same pattern as All Contracts).
  const [text, setText] = useState(query)
  const debounced = useDebounce(text)
  // If the URL's q changes from outside (Back button, "Show all"), show it in the box.
  const [syncedQuery, setSyncedQuery] = useState(query)
  if (query !== syncedQuery) {
    setSyncedQuery(query)
    setText(query)
  }
  useEffect(() => {
    if (debounced !== query) setParam({ q: debounced })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced])

  // Reload when documents change anywhere (an upload finished, a contract deleted…).
  const changes = useDataVersion(['documents', 'contracts'])
  useEffect(() => {
    let ignore = false
    listDocuments()
      .then((r) => {
        if (ignore) return
        setRows(r)
        setError(null)
      })
      .catch((e) => !ignore && setError(e instanceof Error ? e.message : 'Could not load documents.'))
    return () => {
      ignore = true
    }
  }, [reloadKey, changes])

  // While anything is processing, refresh every 2 s so stages and progress move on their own.
  const anyProcessing = rows?.some((r) => r.status === 'processing') ?? false
  useEffect(() => {
    if (!anyProcessing) return
    const timer = setInterval(() => setReloadKey((k) => k + 1), POLL_MS)
    return () => clearInterval(timer)
  }, [anyProcessing])

  const counts = useMemo(() => {
    const c: Record<Tab, number> = { all: 0, completed: 0, processing: 0, failed: 0 }
    const q = query.trim().toLowerCase()
    for (const r of rows ?? []) {
      if (q && !`${r.originalFilename} ${r.contractTitle}`.toLowerCase().includes(q)) continue
      c.all += 1
      c[r.status] += 1
    }
    return c
  }, [rows, query])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return (rows ?? [])
      .filter((r) => (tab === 'all' || r.status === tab) && (!q || `${r.originalFilename} ${r.contractTitle}`.toLowerCase().includes(q)))
      .sort(compare[sort])
  }, [rows, tab, query, sort])

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const visible = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)

  const actions = {
    onPreview: (r: DocumentRow) =>
      setPreview({
        page: 1,
        // No pages given: the preview loads each page's text from the API when it's shown.
        doc: { id: r.id, originalFilename: r.originalFilename, fileSizeBytes: r.fileSizeBytes, pageCount: r.pageCount, isScanned: r.isScanned, status: 'completed', uploadedAt: r.uploadedAt, pages: [] },
      }),
    onReprocess: async (r: DocumentRow) => {
      try {
        await reprocessDocument(r.id) // the "documents changed" signal reloads the list
        toast.success(`Processing “${r.originalFilename}” again`)
      } catch (e) {
        toast.error(errorMessage(e))
      }
    },
    onDelete: (r: DocumentRow) => setPendingDelete(r),
  }

  const confirmDelete = async () => {
    if (!pendingDelete) return
    setDeleting(true)
    try {
      await deleteDocument(pendingDelete.id)
      toast.success('Document deleted')
      setPendingDelete(null)
    } catch (e) {
      toast.error(e instanceof LastDocumentError ? e.message : errorMessage(e, 'Could not delete the document.'))
    } finally {
      setDeleting(false)
    }
  }

  return (
    <>
      <PageHeader
        title="Documents"
        description="Every file you've uploaded, its processing status, and the contract it belongs to."
        actions={
          <Link to="/upload">
            <Button leftIcon={<Upload className="size-4" />}>Upload documents</Button>
          </Link>
        }
      />

      {rows === null && !error ? (
        <div aria-busy="true" aria-label="Loading documents" className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
            {Array.from({ length: 4 }, (_, i) => (
              <Skeleton key={i} className="h-28 rounded-2xl" />
            ))}
          </div>
          <Skeleton className="h-96 rounded-2xl" />
        </div>
      ) : error ? (
        <Card>
          <EmptyState icon={<FileSearch />} title="Couldn't load documents" description={error} action={<Button variant="outline" onClick={() => setReloadKey((k) => k + 1)}>Try again</Button>} />
        </Card>
      ) : (
        <>
          <DocumentStats rows={rows ?? []} />

          <div className="mt-6 space-y-4">
            <Tabs
              value={tab}
              onChange={(v) => setParam({ status: v === 'all' ? null : v })}
              tabs={[
                { value: 'all', label: 'All', count: counts.all },
                { value: 'completed', label: 'Processed', count: counts.completed },
                { value: 'processing', label: 'Processing', count: counts.processing },
                { value: 'failed', label: 'Failed', count: counts.failed },
              ]}
            />
            <div className="flex flex-col gap-3 sm:flex-row">
              <div className="flex-1 sm:max-w-sm">
                <Input value={text} onChange={(e) => setText(e.target.value)} placeholder="Search file or contract name…" aria-label="Search documents" leftIcon={<Search />} />
              </div>
              <div className="sm:w-48">
                <Select aria-label="Sort documents" value={sort} onChange={(e) => setParam({ sort: e.target.value === 'newest' ? null : e.target.value })} options={sortOptions} />
              </div>
            </div>
          </div>

          <Card className="mt-4 overflow-hidden">
            {visible.length === 0 ? (
              rows?.length === 0 ? (
                <EmptyState
                  icon={<FileStack />}
                  title="No documents yet"
                  description="Upload a contract PDF to get started."
                  action={
                    <Link to="/upload">
                      <Button leftIcon={<Upload className="size-4" />}>Upload documents</Button>
                    </Link>
                  }
                />
              ) : (
                <EmptyState
                  icon={<FileSearch />}
                  title={tab === 'failed' && !query ? 'No failed documents' : tab === 'processing' && !query ? 'Nothing processing' : 'No documents match'}
                  description={query ? `Nothing found for “${query}”.` : 'Everything here is in good shape.'}
                  action={
                    <Button
                      variant="outline"
                      onClick={() => {
                        setText('')
                        setParams({})
                      }}
                    >
                      Show all documents
                    </Button>
                  }
                />
              )
            ) : (
              <>
                <div className="hidden md:block">
                  <DocumentTable rows={visible} {...actions} />
                </div>
                <div className="md:hidden">
                  <DocumentCards rows={visible} {...actions} />
                </div>
                <div className="border-t border-border px-5 py-3">
                  <Pagination page={safePage} totalPages={totalPages} total={filtered.length} pageSize={PAGE_SIZE} noun="documents" onPageChange={(p) => setParam({ page: String(p) })} />
                </div>
              </>
            )}
          </Card>
        </>
      )}

      <DocumentPreviewModal document={preview?.doc ?? null} page={preview?.page ?? 1} onPageChange={(p) => setPreview((s) => s && { ...s, page: p })} onClose={() => setPreview(null)} />

      <Modal
        open={pendingDelete !== null}
        onClose={() => !deleting && setPendingDelete(null)}
        size="sm"
        title="Delete this document?"
        description={
          pendingDelete?.ownsDraftContract
            ? `“${pendingDelete.originalFilename}” never finished processing. Deleting it also removes its empty draft contract “${pendingDelete.contractTitle}”.`
            : `“${pendingDelete?.originalFilename}” will be removed from “${pendingDelete?.contractTitle}”, along with its extracted text and search index. If it was the newest version, the contract is analysed again from the one before. This cannot be undone.`
        }
        footer={
          <>
            <Button variant="outline" onClick={() => setPendingDelete(null)} disabled={deleting}>
              Cancel
            </Button>
            <Button variant="danger" loading={deleting} onClick={confirmDelete}>
              Delete permanently
            </Button>
          </>
        }
      />
    </>
  )
}
