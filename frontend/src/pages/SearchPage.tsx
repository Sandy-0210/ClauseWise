import { useEffect, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Bot, FileSearch, Search, Sparkles } from 'lucide-react'
import { Badge, Button, Card, EmptyState, Input, PageHeader, Skeleton } from '@/components/ui'
import { DocumentPreviewModal } from '@/components/contract-details/DocumentPreviewModal'
import { useAsync } from '@/hooks/useAsync'
import { keyWords } from '@/lib/chat'
import { contractTypeLabels } from '@/lib/format'
import { searchByMeaning, type SearchHit } from '@/services/contracts'
import type { ContractDocument } from '@/types'

const EXAMPLES = ['Can I leave before the end date?', 'Who pays for repairs?', 'contracts that renew automatically', 'late payment penalties']

/** Bold the words of the question inside the passage, so you see why it matched. */
function Highlighted({ text, query }: { text: string; query: string }) {
  const words = [...keyWords(query)] // "the", "can", "before"… would light up everywhere
  if (!words.length) return <>{text}</>
  const parts = text.split(new RegExp(`(${words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'gi'))
  return <>{parts.map((p, i) => (words.includes(p.toLowerCase()) ? <mark key={i} className="rounded bg-warning-soft px-0.5 text-fg">{p}</mark> : p))}</>
}

/**
 * Step 7.6 — search inside your contracts by MEANING, not just matching words: /search?q=…
 * Each contract is shown once with its best passage; open the page it came from, the contract, or ask the assistant.
 */
export function SearchPage() {
  const [params, setParams] = useSearchParams()
  const q = (params.get('q') ?? '').trim()
  const [text, setText] = useState(q)
  const [preview, setPreview] = useState<{ doc: ContractDocument; page: number } | null>(null)
  const { data, error, retry } = useAsync(() => (q.length >= 2 ? searchByMeaning(q) : Promise.resolve(null)), [q])
  const loading = q.length >= 2 && data === null && !error

  useEffect(() => {
    document.title = `${q ? `“${q}” · ` : ''}Search contracts · ClauseWise`
  }, [q])

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (text.trim().length >= 2) setParams({ q: text.trim() })
  }

  const openPage = (h: SearchHit) =>
    setPreview({ page: h.pageNumber, doc: { id: h.documentId, originalFilename: h.contractTitle, fileSizeBytes: 0, pageCount: h.pageNumber, isScanned: false, status: 'completed', uploadedAt: '', pages: [] } })

  return (
    <>
      <PageHeader title="Search inside your contracts" description="Ask in your own words. ClauseWise finds passages with the same meaning, even when they use different words." />

      <form onSubmit={submit} role="search" className="flex max-w-2xl gap-2">
        <div className="flex-1">
          <Input value={text} onChange={(e) => setText(e.target.value)} placeholder="e.g. Can I leave before the end date?" aria-label="Search by meaning" leftIcon={<Search />} maxLength={300} autoFocus />
        </div>
        <Button type="submit" disabled={text.trim().length < 2}>Search</Button>
      </form>

      <div className="mt-6">
        {!q ? (
          <Card>
            <EmptyState
              icon={<Sparkles />}
              title="Search by meaning"
              description="Try one of these:"
              action={
                <div className="flex flex-wrap justify-center gap-2">
                  {EXAMPLES.map((ex) => (
                    <Button key={ex} size="sm" variant="outline" onClick={() => { setText(ex); setParams({ q: ex }) }}>{ex}</Button>
                  ))}
                </div>
              }
            />
          </Card>
        ) : loading ? (
          <div className="space-y-3" aria-busy="true" aria-label="Searching">
            {[0, 1, 2].map((i) => <Skeleton key={i} className="h-28 rounded-2xl" />)}
          </div>
        ) : error ? (
          <Card>
            <EmptyState icon={<FileSearch />} title="Search isn't available right now" description={error} action={<Button variant="outline" onClick={retry}>Try again</Button>} />
          </Card>
        ) : !data?.length ? (
          <Card>
            <EmptyState icon={<FileSearch />} title="Nothing found" description={`No passage in your processed contracts is about “${q}”. Try other words, or check the contract has finished processing.`} />
          </Card>
        ) : (
          <ol className="space-y-3" aria-label={`${data.length} contracts found`}>
            {data.map((h) => (
              <li key={h.contractId}>
                <Card className="p-5">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link to={`/contracts/${h.contractId}`} className="font-semibold hover:text-primary hover:underline">{h.contractTitle}</Link>
                    <Badge variant="neutral">{contractTypeLabels[h.contractType] ?? h.contractType}</Badge>
                    <span className="ml-auto text-xs text-fg-subtle" title="How close in meaning the best passage is">
                      {Math.round(h.score * 100)}% match{h.matches > 1 ? ` · ${h.matches} passages` : ''}
                    </span>
                  </div>
                  <blockquote className="mt-3 border-l-2 border-primary pl-3 text-sm leading-relaxed text-fg-muted">
                    <Highlighted text={h.snippet} query={q} />
                  </blockquote>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Button size="sm" variant="outline" onClick={() => openPage(h)}>Page {h.pageNumber}</Button>
                    <Link to={`/assistant?contract=${h.contractId}&q=${encodeURIComponent(q)}`}>
                      <Button size="sm" variant="ghost" leftIcon={<Bot className="size-3.5" />}>Ask the assistant</Button>
                    </Link>
                  </div>
                </Card>
              </li>
            ))}
          </ol>
        )}
      </div>

      <DocumentPreviewModal document={preview?.doc ?? null} page={preview?.page ?? 1} onPageChange={(p) => setPreview((s) => s && { ...s, page: p })} onClose={() => setPreview(null)} />
    </>
  )
}
