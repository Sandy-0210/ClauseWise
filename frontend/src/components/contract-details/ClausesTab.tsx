import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import toast from 'react-hot-toast'
import { Bot, ChevronDown, Copy, FileSearch, Pencil, RotateCw, Search, ShieldAlert, Sparkles, UserRound } from 'lucide-react'
import { Badge, Button, Card, EmptyState, Input, Textarea } from '@/components/ui'
import { clauseTypeLabels } from '@/lib/labels'
import { cn } from '@/lib/utils'
import type { Clause, ClauseType, ContractDetails } from '@/types'
import { PageRef } from './PageRef'

interface Props {
  data: ContractDetails
  onOpenPage: (page: number) => void
  onGoToRisks: () => void
  /** Ask the AI for a new explanation (resolves when saved; throws with the API's message if refused). */
  onExplainAgain: (clauseId: number) => Promise<void>
  /** Save your own explanation. */
  onSaveExplanation: (clauseId: number, text: string) => Promise<void>
}

const importanceVariant = { high: 'danger', medium: 'warning', low: 'neutral' } as const

function ClauseCard({ clause, contractId, riskCount, onOpenPage, onGoToRisks, onExplainAgain, onSaveExplanation }: { clause: Clause; contractId: number; riskCount: number } & Omit<Props, 'data'>) {
  const [showOriginal, setShowOriginal] = useState(false)
  const [explaining, setExplaining] = useState(false)
  const [draft, setDraft] = useState<string | null>(null) // null = not editing
  const [saving, setSaving] = useState(false)

  const explainAgain = async () => {
    setExplaining(true)
    try {
      await onExplainAgain(clause.id)
      setShowOriginal(true) // a fresh AI text: put the clause next to it to check
    } finally {
      setExplaining(false)
    }
  }

  const save = async () => {
    if (!draft?.trim()) return
    setSaving(true)
    try {
      await onSaveExplanation(clause.id, draft)
      setDraft(null)
    } catch {
      /* the page already said why; the editor stays open with the text */
    } finally {
      setSaving(false)
    }
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(clause.originalText)
      toast.success('Clause text copied')
    } catch {
      toast.error('Copy failed — your browser blocked clipboard access')
    }
  }

  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="primary">{clauseTypeLabels[clause.clauseType]}</Badge>
        {clause.importance !== 'low' && <Badge variant={importanceVariant[clause.importance]}>{clause.importance === 'high' ? 'Important' : 'Worth knowing'}</Badge>}
        {riskCount > 0 && (
          <button onClick={onGoToRisks} className="cursor-pointer">
            <Badge variant="orange">
              <ShieldAlert className="size-3" aria-hidden /> {riskCount} risk{riskCount > 1 ? 's' : ''}
            </Badge>
          </button>
        )}
        <PageRef page={clause.pageNumber} onOpen={onOpenPage} className="ml-auto" />
      </div>

      <h3 className="mt-3 font-semibold text-fg">{clause.title}</h3>
      {/* The plain-English explanation is the headline; the legal wording is one click away. */}
      {draft === null ? (
        <>
          <p className="mt-1.5 text-sm leading-relaxed text-fg">{clause.plainEnglish ?? <span className="text-fg-muted">No plain-English explanation yet: see the original wording.</span>}</p>
          {/* Step 6.7's hand review: AI explanations are good but not guaranteed, so they always say who wrote them. */}
          {clause.plainEnglish && clause.plainEnglishSource === 'ai' && (
            <p className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-fg-muted">
              <Sparkles className="size-3.5 text-primary" aria-hidden /> AI-written:
              <button onClick={() => setShowOriginal(true)} className="cursor-pointer font-medium text-primary hover:underline">
                check it against the clause
              </button>
            </p>
          )}
          {clause.plainEnglish && clause.plainEnglishSource === 'user' && (
            <p className="mt-2 flex items-center gap-1.5 text-xs text-fg-muted">
              <UserRound className="size-3.5" aria-hidden /> Your explanation
            </p>
          )}
        </>
      ) : (
        <div className="mt-2 space-y-2">
          <Textarea label="Your explanation" value={draft} onChange={(e) => setDraft(e.target.value)} rows={3} maxLength={2000} autoFocus />
          <div className="flex gap-2">
            <Button size="sm" loading={saving} disabled={!draft.trim()} onClick={save}>Save</Button>
            <Button size="sm" variant="ghost" disabled={saving} onClick={() => setDraft(null)}>Cancel</Button>
          </div>
        </div>
      )}

      {showOriginal && (
        <blockquote className="mt-3 rounded-lg border-l-2 border-primary bg-surface-muted px-4 py-3 text-sm leading-relaxed text-fg-muted italic">
          “{clause.originalText}”
        </blockquote>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
        <button onClick={() => setShowOriginal((s) => !s)} aria-expanded={showOriginal} className="flex cursor-pointer items-center gap-1 font-medium text-primary hover:underline">
          {showOriginal ? 'Hide' : 'Show'} original text
          <ChevronDown className={cn('size-4 transition-transform', showOriginal && 'rotate-180')} aria-hidden />
        </button>
        <button onClick={copy} className="flex cursor-pointer items-center gap-1 text-fg-muted hover:text-fg">
          <Copy className="size-3.5" aria-hidden /> Copy
        </button>
        <button onClick={explainAgain} disabled={explaining || draft !== null} aria-busy={explaining} className="flex cursor-pointer items-center gap-1 text-fg-muted hover:text-fg disabled:cursor-default disabled:opacity-60">
          <RotateCw className={cn('size-3.5', explaining && 'animate-spin')} aria-hidden /> {explaining ? 'Explaining… (up to 20 s)' : 'Explain again'}
        </button>
        <button onClick={() => setDraft(clause.plainEnglish ?? '')} disabled={explaining || draft !== null} className="flex cursor-pointer items-center gap-1 text-fg-muted hover:text-fg disabled:cursor-default disabled:opacity-60">
          <Pencil className="size-3.5" aria-hidden /> Edit
        </button>
        <Link
          to={`/assistant?contract=${contractId}&q=${encodeURIComponent(`Explain the "${clause.title}" clause and what it means for me`)}`}
          className="flex items-center gap-1 text-fg-muted hover:text-fg"
        >
          <Bot className="size-3.5" aria-hidden /> Ask AI
        </Link>
        <span className="ml-auto text-xs text-fg-subtle" title="How sure the AI is about this clause's category">
          AI confidence {Math.round(clause.confidence * 100)}%
        </span>
      </div>
    </Card>
  )
}

export function ClausesTab({ data, onOpenPage, onGoToRisks, onExplainAgain, onSaveExplanation }: Props) {
  const [type, setType] = useState<ClauseType | 'all'>('all')
  const [search, setSearch] = useState('')

  // Only offer filter chips for clause types this contract actually has.
  const typeCounts = useMemo(() => {
    const m = new Map<ClauseType, number>()
    for (const c of data.clauses) m.set(c.clauseType, (m.get(c.clauseType) ?? 0) + 1)
    return [...m]
  }, [data.clauses])

  const risksByClause = useMemo(() => {
    const m = new Map<number, number>()
    for (const r of data.risks) if (r.clauseId && r.reviewStatus !== 'dismissed') m.set(r.clauseId, (m.get(r.clauseId) ?? 0) + 1)
    return m
  }, [data.risks])

  const q = search.trim().toLowerCase()
  const visible = data.clauses.filter(
    (c) => (type === 'all' || c.clauseType === type) && (!q || `${c.title} ${c.plainEnglish ?? ''} ${c.originalText}`.toLowerCase().includes(q)),
  )

  if (data.clauses.length === 0) {
    return (
      <Card>
        <EmptyState icon={<FileSearch />} title="No clauses extracted" description="The AI didn't find classifiable clauses in this document." />
      </Card>
    )
  }

  // A selected chip's count is drawn at full strength: at 70 % it failed WCAG contrast on the tinted background (4.19:1, 7.9).
  const chip = (active: boolean) =>
    cn(
      'inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1 text-sm transition-colors',
      active ? 'border-primary bg-primary-soft text-primary-soft-fg' : 'border-border bg-surface text-fg-muted hover:text-fg',
    )

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by clause type">
          <button className={chip(type === 'all')} aria-pressed={type === 'all'} onClick={() => setType('all')}>
            All <span className={cn('text-xs', type !== 'all' && 'opacity-70')}>{data.clauses.length}</span>
          </button>
          {typeCounts.map(([t, n]) => (
            <button key={t} className={chip(type === t)} aria-pressed={type === t} onClick={() => setType(t)}>
              {clauseTypeLabels[t]} <span className={cn('text-xs', type !== t && 'opacity-70')}>{n}</span>
            </button>
          ))}
        </div>
        <div className="lg:ml-auto lg:w-64">
          <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search clauses…" aria-label="Search clauses" leftIcon={<Search />} />
        </div>
      </div>

      {visible.length === 0 ? (
        <Card>
          <EmptyState icon={<Search />} title="No clauses match" description="Try another word or clause type." />
        </Card>
      ) : (
        <div className="space-y-3">
          {visible.map((c) => (
            <ClauseCard
              key={c.id}
              clause={c}
              contractId={data.contract.id}
              riskCount={risksByClause.get(c.id) ?? 0}
              onOpenPage={onOpenPage}
              onGoToRisks={onGoToRisks}
              onExplainAgain={onExplainAgain}
              onSaveExplanation={onSaveExplanation}
            />
          ))}
        </div>
      )}
    </div>
  )
}
