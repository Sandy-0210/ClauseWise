import { useMemo, useState } from 'react'
import { ChevronDown, Files, Search } from 'lucide-react'
import { Button, Checkbox, Input, Modal } from '@/components/ui'
import { scopeLabel, type ScopeValue } from '@/lib/chat'
import { cn } from '@/lib/utils'

interface Props {
  value: ScopeValue
  contracts: { id: number; title: string }[]
  onChange: (v: ScopeValue) => void
  disabled?: boolean
}

/**
 * Chooses which contracts the assistant may search. This is RAG's first safety rule:
 * retrieval is filtered to exactly these contracts (and, on the server, to the logged-in user).
 */
export function ScopePicker({ value, contracts, onChange, disabled }: Props) {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState<ScopeValue>(value)
  const [search, setSearch] = useState('')

  const visible = useMemo(() => contracts.filter((c) => c.title.toLowerCase().includes(search.trim().toLowerCase())), [contracts, search])
  const invalid = draft.scope === 'selected' && draft.contractIds.length === 0

  const toggle = (id: number) =>
    setDraft((d) => ({ scope: 'selected', contractIds: d.contractIds.includes(id) ? d.contractIds.filter((x) => x !== id) : [...d.contractIds, id] }))

  return (
    <>
      <button
        onClick={() => {
          setDraft(value)
          setSearch('')
          setOpen(true)
        }}
        disabled={disabled}
        className="flex max-w-full min-w-0 cursor-pointer items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs font-medium text-fg-muted hover:bg-surface-muted hover:text-fg disabled:cursor-not-allowed disabled:opacity-60"
        aria-label={`Search scope: ${scopeLabel(value, contracts)}. Change`}
      >
        <Files className="size-3.5 shrink-0" aria-hidden />
        <span className="truncate">{scopeLabel(value, contracts)}</span>
        <ChevronDown className="size-3.5 shrink-0" aria-hidden />
      </button>

      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title="What should the assistant search?"
        description="Answers only use the contracts you choose here."
        footer={
          <>
            <Button variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
            <Button
              disabled={invalid}
              onClick={() => {
                onChange(draft.scope === 'all' ? { scope: 'all', contractIds: [] } : draft)
                setOpen(false)
              }}
            >
              Apply
            </Button>
          </>
        }
      >
        <div role="radiogroup" aria-label="Scope" className="grid grid-cols-2 gap-2">
          {(['all', 'selected'] as const).map((s) => (
            <button
              key={s}
              role="radio"
              aria-checked={draft.scope === s}
              onClick={() => setDraft((d) => ({ ...d, scope: s }))}
              className={cn('cursor-pointer rounded-xl border p-3 text-left text-sm transition-colors', draft.scope === s ? 'border-primary bg-primary-soft/50' : 'border-border hover:bg-surface-muted')}
            >
              <p className="font-medium">{s === 'all' ? 'All contracts' : 'Selected contracts'}</p>
              <p className="mt-0.5 text-xs text-fg-muted">{s === 'all' ? `Search all ${contracts.length}` : 'Pick one or more'}</p>
            </button>
          ))}
        </div>

        {draft.scope === 'selected' && (
          <div className="mt-4">
            <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Filter contracts…" aria-label="Filter contracts" leftIcon={<Search />} />
            <ul className="mt-2 max-h-64 divide-y divide-border overflow-y-auto rounded-xl border border-border">
              {visible.map((c) => (
                <li key={c.id}>
                  <label className="flex cursor-pointer items-center gap-3 px-3 py-2.5 text-sm hover:bg-surface-muted">
                    <Checkbox checked={draft.contractIds.includes(c.id)} onChange={() => toggle(c.id)} />
                    <span className="min-w-0 truncate">{c.title}</span>
                  </label>
                </li>
              ))}
              {visible.length === 0 && <li className="px-3 py-4 text-center text-sm text-fg-muted">No contracts match.</li>}
            </ul>
            <p className={cn('mt-2 text-xs', invalid ? 'text-danger-soft-fg' : 'text-fg-muted')}>
              {invalid ? 'Select at least one contract.' : `${draft.contractIds.length} selected`}
            </p>
          </div>
        )}
      </Modal>
    </>
  )
}
