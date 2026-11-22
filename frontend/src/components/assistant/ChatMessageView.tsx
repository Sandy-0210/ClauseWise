import { Fragment, type ReactNode } from 'react'
import toast from 'react-hot-toast'
import { Bot, Copy, FileText, SearchX, Square, ThumbsDown, ThumbsUp } from 'lucide-react'
import { focusSnippet } from '@/lib/chat'
import { cn } from '@/lib/utils'
import type { ChatMessage, ChatSource } from '@/types'

/**
 * Tiny, safe "markdown": **bold**, "- " bullet lines, and [n] citation markers.
 * We build React elements ourselves instead of injecting HTML (dangerouslySetInnerHTML),
 * so text that comes from documents or the AI can never run as code (XSS protection).
 */
function renderInline(text: string, onCite: (n: number) => void, citeOk: (n: number) => boolean): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|\[\d+\])/g).map((part, i) => {
    const bold = /^\*\*([^*]+)\*\*$/.exec(part)
    if (bold) return <strong key={i} className="font-semibold text-fg">{bold[1]}</strong>
    const cite = /^\[(\d+)\]$/.exec(part)
    if (cite && citeOk(Number(cite[1]))) {
      const n = Number(cite[1])
      return (
        <button
          key={i}
          onClick={() => onCite(n)}
          aria-label={`Source ${n}`}
          className="mx-0.5 inline-flex h-4 min-w-4 -translate-y-0.5 cursor-pointer items-center justify-center rounded bg-primary-soft px-1 align-middle text-[10px] font-semibold text-primary-soft-fg hover:bg-primary hover:text-primary-fg"
        >
          {n}
        </button>
      )
    }
    return <Fragment key={i}>{part}</Fragment>
  })
}

export function MessageContent({ text, onCite, citeOk = () => true }: { text: string; onCite: (n: number) => void; citeOk?: (n: number) => boolean }) {
  const blocks: ReactNode[] = []
  let bullets: string[] = []
  const flush = () => {
    if (bullets.length) {
      blocks.push(
        <ul key={`ul-${blocks.length}`} className="my-1 list-disc space-y-1.5 pl-5 marker:text-fg-subtle">
          {bullets.map((b, i) => <li key={i}>{renderInline(b, onCite, citeOk)}</li>)}
        </ul>,
      )
      bullets = []
    }
  }
  for (const line of text.split('\n')) {
    if (line.startsWith('- ')) bullets.push(line.slice(2))
    else {
      flush()
      if (line.trim()) blocks.push(<p key={`p-${blocks.length}`}>{renderInline(line, onCite, citeOk)}</p>)
    }
  }
  flush()
  return <div className="space-y-2 leading-relaxed">{blocks}</div>
}

/** The evidence list under an answer: which document, which page, and the exact passage. */
function Sources({ messageId, answer, sources, onOpen, highlighted }: { messageId: number; answer: string; sources: ChatSource[]; onOpen: (s: ChatSource) => void; highlighted: number | null }) {
  return (
    <div className="mt-3">
      <p className="mb-1.5 text-xs font-medium text-fg-subtle">Sources</p>
      <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {sources.map((s) => (
          <li key={s.index} id={`src-${messageId}-${s.index}`}>
            <button
              onClick={() => onOpen(s)}
              className={cn(
                'flex h-full w-full cursor-pointer flex-col gap-1 rounded-xl border bg-surface p-3 text-left transition-colors hover:border-primary/60',
                highlighted === s.index ? 'border-primary ring-2 ring-primary/20' : 'border-border',
              )}
            >
              <span className="flex items-center gap-1.5 text-xs">
                <span className="flex size-4 items-center justify-center rounded bg-primary-soft text-[10px] font-semibold text-primary-soft-fg">{s.index}</span>
                <FileText className="size-3.5 shrink-0 text-fg-subtle" aria-hidden />
                <span className="min-w-0 truncate font-medium text-fg">{s.contractTitle}</span>
                <span className="ml-auto shrink-0 font-mono text-[11px] text-fg-muted">p. {s.pageNumber}</span>
              </span>
              <span className="line-clamp-3 text-xs text-fg-muted italic">“{focusSnippet(s.snippet, answer)}”</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}

interface Props {
  message: ChatMessage
  highlightedSource: number | null
  onCite: (n: number) => void
  onOpenSource: (s: ChatSource) => void
  onFeedback?: (f: 'up' | 'down' | null) => void
}

export function ChatMessageView({ message: m, highlightedSource, onCite, onOpenSource, onFeedback }: Props) {
  if (m.role === 'user') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm whitespace-pre-wrap text-primary-fg">{m.content}</div>
      </div>
    )
  }

  const copy = async () => {
    try {
      // Copy plain text: strip ** and keep [n] markers readable.
      await navigator.clipboard.writeText(m.content.replace(/\*\*/g, ''))
      toast.success('Answer copied')
    } catch {
      toast.error('Copy failed — clipboard access was blocked')
    }
  }

  return (
    <div className="flex gap-3">
      <span className={cn('flex size-8 shrink-0 items-center justify-center rounded-full', m.grounded ? 'bg-primary-soft text-primary-soft-fg' : 'bg-surface-muted text-fg-muted')}>
        {m.grounded ? <Bot className="size-4" aria-hidden /> : <SearchX className="size-4" aria-hidden />}
      </span>
      <div className="min-w-0 flex-1 text-sm text-fg">
        <MessageContent text={m.content} onCite={onCite} citeOk={(n) => m.sources.some((s) => s.index === n)} />
        {m.stopped && (
          <p className="mt-2 flex items-center gap-1.5 text-xs text-fg-subtle">
            <Square className="size-3" aria-hidden /> Stopped before finishing
          </p>
        )}
        {m.sources.length > 0 && <Sources messageId={m.id} answer={m.content} sources={m.sources} onOpen={onOpenSource} highlighted={highlightedSource} />}
        <div className="mt-2 flex items-center gap-1 text-fg-subtle">
          <button onClick={copy} className="cursor-pointer rounded-md p-1.5 hover:bg-surface-muted hover:text-fg" aria-label="Copy answer" title="Copy">
            <Copy className="size-3.5" />
          </button>
          {onFeedback && (
            <>
              <button
                onClick={() => onFeedback(m.feedback === 'up' ? null : 'up')}
                aria-pressed={m.feedback === 'up'}
                aria-label="Helpful"
                title="Helpful"
                className={cn('cursor-pointer rounded-md p-1.5 hover:bg-surface-muted hover:text-fg', m.feedback === 'up' && 'text-success')}
              >
                <ThumbsUp className="size-3.5" />
              </button>
              <button
                onClick={() => onFeedback(m.feedback === 'down' ? null : 'down')}
                aria-pressed={m.feedback === 'down'}
                aria-label="Not helpful"
                title="Not helpful"
                className={cn('cursor-pointer rounded-md p-1.5 hover:bg-surface-muted hover:text-fg', m.feedback === 'down' && 'text-danger-soft-fg')}
              >
                <ThumbsDown className="size-3.5" />
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
