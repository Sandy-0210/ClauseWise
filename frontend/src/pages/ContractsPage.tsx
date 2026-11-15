import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import toast from 'react-hot-toast'
import { AnimatePresence, motion } from 'framer-motion'
import { Archive, Columns2, Download, FileSearch, FileText, Trash2, Upload, X } from 'lucide-react'
import { Button, Card, EmptyState, Modal, PageHeader, Pagination, Skeleton } from '@/components/ui'
import { ContractCardList } from '@/components/contracts/ContractCardList'
import { ContractFilters } from '@/components/contracts/ContractFilters'
import { ContractTable } from '@/components/contracts/ContractTable'
import { errorMessage } from '@/hooks/useAsync'
import { useContractQuery } from '@/hooks/useContractQuery'
import { useDataVersion } from '@/hooks/useDataVersion'
import { downloadCsv } from '@/lib/csv'
import { contractTypeLabels } from '@/lib/format'
import {
  archiveContracts,
  deleteContracts,
  listAllContracts,
  listContracts,
  restoreContract,
  restoreContracts,
  toggleFavorite,
  type ContractListResult,
  type SortField,
  type StatusTab,
} from '@/services/contracts'
import type { Contract } from '@/types'

const PAGE_SIZE = 10

const statusTabLabel: Record<StatusTab, string> = {
  all: '',
  active: 'active',
  expiring_soon: 'expiring',
  expired: 'expired',
  archived: 'archived',
}

/** Which way a column sorts the first time you click it. */
const defaultOrder: Record<SortField, 'asc' | 'desc'> = {
  title: 'asc',
  expiryDate: 'asc',
  createdAt: 'desc',
  riskScore: 'desc',
  contractValue: 'desc',
}

function TableSkeleton() {
  return (
    <div className="space-y-px p-5" aria-label="Loading contracts">
      {Array.from({ length: 6 }, (_, i) => (
        <div key={i} className="flex items-center gap-4 py-3">
          <Skeleton className="size-4" />
          <div className="flex-1 space-y-2">
            <Skeleton className="h-4 w-2/5" />
            <Skeleton className="h-3 w-1/4" />
          </div>
          <Skeleton className="hidden h-6 w-20 rounded-full md:block" />
          <Skeleton className="hidden h-6 w-16 rounded-full md:block" />
          <Skeleton className="h-4 w-16" />
        </div>
      ))}
    </div>
  )
}

export function ContractsPage() {
  const queryApi = useContractQuery()
  const { query, update, clearFilters, hasFilters } = queryApi

  const [result, setResult] = useState<ContractListResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [pendingDelete, setPendingDelete] = useState<Contract[] | null>(null)
  const [deleting, setDeleting] = useState(false)

  // After a change made here, the services' "contracts changed" signal reloads the list (see `changes` below);
  // `refresh` is only for the "Try again" button.
  const refresh = useCallback(() => setReloadKey((k) => k + 1), [])

  // "Loading" is DERIVED, not stored separately: we are loading whenever the request we want
  // (current filters + reload counter) is not the one whose answer we last received.
  // Also reload when contracts change elsewhere (an upload finished, a contract deleted on its own page…).
  const changes = useDataVersion(['contracts'])
  const requestKey = `${JSON.stringify(query)}#${reloadKey}#${changes}`
  const [loadedKey, setLoadedKey] = useState<string | null>(null)
  const loading = loadedKey !== requestKey

  // Fetch whenever the filters (URL) change. `ignore` drops answers to outdated requests:
  // if you type fast, an older, slower response must not overwrite a newer one.
  useEffect(() => {
    let ignore = false
    listContracts({ ...query, pageSize: PAGE_SIZE })
      .then((r) => {
        if (ignore) return
        setResult(r)
        setError(null)
        setLoadedKey(requestKey)
        // e.g. you deleted the last row on page 3 → the server answered with page 2; fix the URL.
        if (r.page !== query.page) update({ page: r.page })
      })
      .catch((e) => {
        if (ignore) return
        setError(e instanceof Error ? e.message : 'Could not load contracts.')
        setLoadedKey(requestKey)
      })
    return () => {
      ignore = true
    }
  }, [query, requestKey, update])

  // A new filter or page means a different set of rows — start with nothing selected.
  // React's recommended pattern for "reset state when an input changes": compare during render.
  const [selectionQuery, setSelectionQuery] = useState(query)
  if (selectionQuery !== query) {
    setSelectionQuery(query)
    setSelected(new Set())
  }

  const items = result?.items ?? []

  // ---------- actions ----------
  const handleToggleFavorite = async (c: Contract) => {
    // "Optimistic update": change the screen first, undo if the server says no.
    setResult((r) => r && { ...r, items: r.items.map((x) => (x.id === c.id ? { ...x, isFavorite: !x.isFavorite } : x)) })
    try {
      const now = await toggleFavorite(c.id)
      toast.success(now ? 'Added to favourites' : 'Removed from favourites')
    } catch {
      setResult((r) => r && { ...r, items: r.items.map((x) => (x.id === c.id ? { ...x, isFavorite: c.isFavorite } : x)) })
      toast.error('Could not update favourite')
    }
  }

  const archive = async (ids: number[]) => {
    try {
      await archiveContracts(ids)
    } catch (e) {
      toast.error(errorMessage(e))
      return
    }
    setSelected(new Set())
    toast(
      (t) => (
        <span className="flex items-center gap-3">
          {ids.length === 1 ? 'Contract archived' : `${ids.length} contracts archived`}
          <button
            className="cursor-pointer font-semibold text-primary hover:underline"
            onClick={async () => {
              toast.dismiss(t.id)
              try {
                await restoreContracts(ids) // the API works each status out again from its dates
                toast.success('Restored')
              } catch (e) {
                toast.error(errorMessage(e))
              }
            }}
          >
            Undo
          </button>
        </span>
      ),
      { duration: 6000, icon: '🗄️' },
    )
  }

  const restore = async (c: Contract) => {
    try {
      await restoreContract(c.id)
      toast.success('Contract restored')
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  const confirmDelete = async () => {
    if (!pendingDelete) return
    setDeleting(true)
    try {
      await deleteContracts(pendingDelete.map((c) => c.id))
    } catch (e) {
      toast.error(errorMessage(e)) // the confirm dialog stays open so the user can retry or cancel
      return
    } finally {
      setDeleting(false)
    }
    toast.success(pendingDelete.length === 1 ? 'Contract deleted' : `${pendingDelete.length} contracts deleted`)
    setPendingDelete(null)
    setSelected(new Set())
  }

  const exportCsv = async () => {
    // Export every matching contract, not just the visible page.
    let all: Contract[]
    try {
      all = await listAllContracts(query)
    } catch (e) {
      toast.error(errorMessage(e))
      return
    }
    downloadCsv(
      `clausewise-contracts-${new Date().toISOString().slice(0, 10)}.csv`,
      ['Title', 'Type', 'Counterparty', 'Status', 'Risk level', 'Risk score', 'Value (INR)', 'Effective date', 'Expiry date', 'Auto-renewal', 'Notice (days)'],
      all.map((c) => [
        c.title,
        contractTypeLabels[c.contractType],
        c.counterparty,
        c.status,
        c.riskLevel,
        c.riskScore,
        c.contractValue,
        c.effectiveDate,
        c.expiryDate,
        c.autoRenewal === null ? null : c.autoRenewal ? 'Yes' : 'No',
        c.noticePeriodDays,
      ]),
    )
    toast.success(`Exported ${all.length} contract${all.length === 1 ? '' : 's'}`)
  }

  const rowActions = {
    onToggleFavorite: handleToggleFavorite,
    onArchive: (c: Contract) => archive([c.id]),
    onRestore: restore,
    onDelete: (c: Contract) => setPendingDelete([c]),
  }

  const toggleSelect = (id: number) =>
    setSelected((s) => {
      const next = new Set(s)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })

  const toggleSelectAll = () =>
    setSelected((s) => (items.every((c) => s.has(c.id)) ? new Set() : new Set(items.map((c) => c.id))))

  const onSort = (field: SortField) =>
    update({ sortBy: field, order: query.sortBy === field ? (query.order === 'asc' ? 'desc' : 'asc') : defaultOrder[field] })

  const selectedContracts = items.filter((c) => selected.has(c.id))
  // True when the only "filter" is the chosen tab (e.g. an empty Archived tab) — needs a different message.
  const onlyTabFilter =
    query.status !== 'all' && !query.search && query.contractType === 'all' && query.riskLevel === 'all' && !query.favoritesOnly

  // ---------- render ----------
  return (
    <>
      <PageHeader
        title="All Contracts"
        description="Search, filter, and manage every contract in your portfolio."
        actions={
          <>
            <Button variant="outline" leftIcon={<Download className="size-4" />} onClick={exportCsv} disabled={!result || result.total === 0}>
              Export CSV
            </Button>
            <Link to="/upload">
              <Button leftIcon={<Upload className="size-4" />}>Upload contract</Button>
            </Link>
          </>
        }
      />

      <ContractFilters {...queryApi} statusCounts={result?.statusCounts ?? null} />
      {/* The box above matches titles and parties; this searches what the contracts SAY (step 7.6). */}
      <p className="mt-2 text-sm text-fg-muted">
        Looking for something written inside a contract?{' '}
        <Link to={query.search ? `/search?q=${encodeURIComponent(query.search)}` : '/search'} className="font-medium text-primary hover:underline">
          Search the text by meaning
        </Link>
      </p>

      <Card className="mt-4 overflow-hidden">
        {/* Bulk action bar — slides in when rows are selected. */}
        <AnimatePresence initial={false}>
          {selected.size > 0 && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              className="overflow-hidden border-b border-border bg-primary-soft/50"
            >
              <div className="flex flex-wrap items-center gap-2 px-5 py-2.5">
                <span className="mr-auto text-sm font-medium text-primary-soft-fg" aria-live="polite">
                  {selected.size} selected
                </span>
                {selected.size === 2 && (
                  <Link to={`/contracts/compare?a=${[...selected][0]}&b=${[...selected][1]}`}>
                    <Button size="sm" variant="outline" leftIcon={<Columns2 className="size-3.5" />}>
                      Compare
                    </Button>
                  </Link>
                )}
                {query.status !== 'archived' && (
                  <Button size="sm" variant="outline" leftIcon={<Archive className="size-3.5" />} onClick={() => archive([...selected])}>
                    Archive
                  </Button>
                )}
                <Button size="sm" variant="danger" leftIcon={<Trash2 className="size-3.5" />} onClick={() => setPendingDelete(selectedContracts)}>
                  Delete
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())} aria-label="Clear selection">
                  <X className="size-4" />
                </Button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {loading && !result ? (
          <TableSkeleton />
        ) : error ? (
          <EmptyState icon={<FileSearch />} title="Couldn't load contracts" description={error} action={<Button variant="outline" onClick={refresh}>Try again</Button>} />
        ) : items.length === 0 ? (
          onlyTabFilter ? (
            <EmptyState
              icon={<FileSearch />}
              title={`No ${statusTabLabel[query.status]} contracts`}
              description={query.status === 'archived' ? 'Contracts you archive will appear here.' : 'Nothing in this tab right now.'}
              action={<Button variant="outline" onClick={() => update({ status: 'all' })}>View all contracts</Button>}
            />
          ) : hasFilters ? (
            <EmptyState
              icon={<FileSearch />}
              title="No contracts match"
              description={query.search ? `Nothing found for "${query.search}" with the current filters.` : 'Try a different filter or tab.'}
              action={<Button variant="outline" onClick={clearFilters}>Clear filters</Button>}
            />
          ) : (
            <EmptyState
              icon={<FileText />}
              title="No contracts yet"
              description="Upload your first PDF and ClauseWise will summarise it, find key clauses, and flag risks."
              action={
                <Link to="/upload">
                  <Button leftIcon={<Upload className="size-4" />}>Upload contract</Button>
                </Link>
              }
            />
          )
        ) : (
          // While a new page/filter loads, keep showing the old rows (dimmed) instead of flashing a skeleton.
          <div className={loading ? 'pointer-events-none opacity-60 transition-opacity' : 'transition-opacity'} aria-busy={loading}>
            <div className="hidden md:block">
              <ContractTable
                contracts={items}
                selected={selected}
                onToggleSelect={toggleSelect}
                onToggleSelectAll={toggleSelectAll}
                sortBy={query.sortBy}
                order={query.order}
                onSort={onSort}
                {...rowActions}
              />
            </div>
            <div className="md:hidden">
              <ContractCardList contracts={items} selected={selected} onToggleSelect={toggleSelect} {...rowActions} />
            </div>
          </div>
        )}

        {result && result.total > 0 && (
          <div className="border-t border-border px-5 py-3">
            <Pagination page={result.page} totalPages={result.totalPages} total={result.total} pageSize={result.pageSize} noun="contracts" onPageChange={(page) => update({ page })} />
          </div>
        )}
      </Card>

      <Modal
        open={pendingDelete !== null}
        onClose={() => !deleting && setPendingDelete(null)}
        size="sm"
        title={pendingDelete?.length === 1 ? 'Delete this contract?' : `Delete ${pendingDelete?.length} contracts?`}
        description="This permanently removes the contract, its documents, AI analysis, and reminders. It cannot be undone."
        footer={
          <>
            <Button variant="outline" onClick={() => setPendingDelete(null)} disabled={deleting}>
              Cancel
            </Button>
            <Button variant="danger" onClick={confirmDelete} loading={deleting}>
              Delete permanently
            </Button>
          </>
        }
      >
        <ul className="max-h-40 space-y-1 overflow-y-auto text-sm text-fg">
          {pendingDelete?.map((c) => (
            <li key={c.id} className="truncate">• {c.title}</li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-fg-muted">Tip: use Archive instead if you might need it later.</p>
      </Modal>
    </>
  )
}
