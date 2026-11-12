import { useState, type FormEvent } from 'react'
import { NavLink } from 'react-router-dom'
import { MessageSquare, MoreHorizontal, Pencil, Plus, Trash2 } from 'lucide-react'
import { Button, DropdownMenu, Input, Modal } from '@/components/ui'
import { formatRelativeTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { ChatSession } from '@/types'

type SessionSummary = Omit<ChatSession, 'messages'>

interface Props {
  sessions: SessionSummary[] | null
  onNewChat: () => void
  onRename: (id: number, title: string) => Promise<void>
  onDelete: (id: number) => Promise<void>
  onNavigate?: () => void
  /** Set when the history failed to load; shows a retry link instead of "Loading…". */
  error?: string | null
  onRetry?: () => void
}

/** Left column: chat history (FR-6.5 — revisit, rename, delete sessions). */
export function SessionList({ sessions, onNewChat, onRename, onDelete, onNavigate, error, onRetry }: Props) {
  const [renaming, setRenaming] = useState<SessionSummary | null>(null)
  const [title, setTitle] = useState('')
  const [deleting, setDeleting] = useState<SessionSummary | null>(null)
  const [busy, setBusy] = useState(false)

  const submitRename = async (e: FormEvent) => {
    e.preventDefault()
    if (!renaming || !title.trim()) return
    setBusy(true)
    try {
      await onRename(renaming.id, title)
      setRenaming(null)
    } catch {
      // The page already showed the error; keep the dialog open so the user can retry.
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex h-full flex-col">
      <div className="p-3">
        <Button className="w-full" leftIcon={<Plus className="size-4" />} onClick={onNewChat}>
          New chat
        </Button>
      </div>
      <p className="px-4 pb-1 text-[11px] font-semibold tracking-wider text-fg-subtle uppercase">Recent chats</p>
      <nav aria-label="Chat history" className="flex-1 overflow-y-auto px-2 pb-3">
        {sessions === null && error ? (
          <div role="alert" className="px-2 py-3 text-sm text-fg-muted">
            <p>Couldn't load your chats.</p>
            {onRetry && (
              <button onClick={onRetry} className="mt-1 cursor-pointer font-medium text-primary hover:underline">
                Try again
              </button>
            )}
          </div>
        ) : sessions === null ? (
          <p className="px-2 py-3 text-sm text-fg-muted">Loading…</p>
        ) : sessions.length === 0 ? (
          <p className="px-2 py-3 text-sm text-fg-muted">No chats yet. Ask your first question!</p>
        ) : (
          <ul className="space-y-0.5">
            {sessions.map((s) => (
              <li key={s.id} className="group relative">
                <NavLink
                  to={`/assistant/${s.id}`}
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    cn('flex items-start gap-2.5 rounded-lg py-2 pr-9 pl-2.5 text-sm transition-colors', isActive ? 'bg-primary-soft text-primary-soft-fg' : 'text-fg-muted hover:bg-surface-muted hover:text-fg')
                  }
                >
                  <MessageSquare className="mt-0.5 size-4 shrink-0" aria-hidden />
                  <span className="min-w-0">
                    <span className="block truncate font-medium">{s.title}</span>
                    <span className="block text-xs opacity-75">
                      {s.scope === 'all' ? 'All contracts' : `${s.contractIds.length} contract${s.contractIds.length > 1 ? 's' : ''}`} · {formatRelativeTime(s.updatedAt)}
                    </span>
                  </span>
                </NavLink>
                <div className="absolute top-1.5 right-1 opacity-0 transition-opacity group-focus-within:opacity-100 group-hover:opacity-100 [&:has([aria-expanded=true])]:opacity-100">
                  <DropdownMenu
                    width={180}
                    items={[
                      { label: 'Rename', icon: <Pencil />, onSelect: () => (setTitle(s.title), setRenaming(s)) },
                      { label: 'Delete', icon: <Trash2 />, danger: true, onSelect: () => setDeleting(s) },
                    ]}
                    trigger={(props) => (
                      <button {...props} aria-label={`Options for chat “${s.title}”`} className="flex size-7 cursor-pointer items-center justify-center rounded-md text-fg-subtle hover:bg-surface hover:text-fg">
                        <MoreHorizontal className="size-4" />
                      </button>
                    )}
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
      </nav>

      <Modal
        open={renaming !== null}
        onClose={() => !busy && setRenaming(null)}
        size="sm"
        title="Rename chat"
        footer={
          <>
            <Button variant="outline" onClick={() => setRenaming(null)} disabled={busy}>Cancel</Button>
            <Button type="submit" form="rename-chat" loading={busy} disabled={!title.trim()}>Save</Button>
          </>
        }
      >
        <form id="rename-chat" onSubmit={submitRename}>
          <Input label="Chat name" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={120} autoFocus />
        </form>
      </Modal>

      <Modal
        open={deleting !== null}
        onClose={() => !busy && setDeleting(null)}
        size="sm"
        title="Delete this chat?"
        description={`“${deleting?.title}” and all its messages will be deleted. Your contracts aren't affected.`}
        footer={
          <>
            <Button variant="outline" onClick={() => setDeleting(null)} disabled={busy}>Cancel</Button>
            <Button
              variant="danger"
              loading={busy}
              onClick={async () => {
                if (!deleting) return
                setBusy(true)
                try {
                  await onDelete(deleting.id)
                  setDeleting(null)
                } catch {
                  // Error already shown by the page; the dialog stays open.
                } finally {
                  setBusy(false)
                }
              }}
            >
              Delete chat
            </Button>
          </>
        }
      />
    </div>
  )
}
