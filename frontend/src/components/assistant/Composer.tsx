import { useEffect, useRef, type KeyboardEvent } from 'react'
import { ArrowUp, Square } from 'lucide-react'
import { MAX_QUESTION_LENGTH } from '@/lib/chat'
import { cn } from '@/lib/utils'

interface Props {
  value: string
  onChange: (v: string) => void
  onSend: () => void
  onStop: () => void
  busy: boolean
  disabled?: boolean
  placeholder?: string
}

/**
 * The message box.
 * - Enter sends, Shift+Enter adds a new line (the usual chat convention).
 * - Grows with the text up to ~6 lines, then scrolls.
 * - While an answer streams, the send button becomes a Stop button.
 */
export function Composer({ value, onChange, onSend, onStop, busy, disabled = false, placeholder }: Props) {
  const ref = useRef<HTMLTextAreaElement>(null)

  // Auto-grow: reset to 'auto' so it can also shrink, then fit the content (max 160 px).
  // Re-measure when the text changes AND when the box's width changes: a measurement taken while
  // the page was still laying out (box very narrow) once left an empty box 160 px tall.
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const fit = () => {
      el.style.height = 'auto'
      el.style.height = `${Math.min(el.scrollHeight, 160)}px`
    }
    fit()
    let lastWidth = el.clientWidth
    const observer = new ResizeObserver(() => {
      if (el.clientWidth !== lastWidth) {
        lastWidth = el.clientWidth
        fit()
      }
    })
    observer.observe(el)
    return () => observer.disconnect()
  }, [value])

  const canSend = !busy && !disabled && value.trim().length > 0 && value.length <= MAX_QUESTION_LENGTH

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    // isComposing: don't send while an input method (e.g. Hindi/Tamil keyboard) is still composing a word.
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      if (canSend) onSend()
    }
  }

  const over = value.length > MAX_QUESTION_LENGTH

  return (
    <div className={cn('rounded-2xl border bg-surface shadow-card transition-colors focus-within:border-primary focus-within:ring-4 focus-within:ring-primary/10', over ? 'border-danger' : 'border-border')}>
      <textarea
        ref={ref}
        rows={1}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={onKeyDown}
        disabled={disabled}
        placeholder={placeholder ?? 'Ask about your contracts…'}
        aria-label="Your question"
        className="block w-full resize-none bg-transparent px-4 pt-3 text-sm text-fg placeholder:text-fg-subtle focus:outline-none disabled:opacity-60"
      />
      <div className="flex items-center justify-between gap-2 px-3 pb-2.5 pt-1">
        <span className={cn('text-[11px]', over ? 'text-danger-soft-fg' : 'text-fg-subtle')}>
          {over ? `${value.length - MAX_QUESTION_LENGTH} characters too long` : 'Enter to send · Shift+Enter for a new line'}
        </span>
        {busy ? (
          <button onClick={onStop} aria-label="Stop generating" title="Stop" className="flex size-8 cursor-pointer items-center justify-center rounded-lg bg-fg text-bg hover:opacity-90">
            <Square className="size-3.5 fill-current" />
          </button>
        ) : (
          <button
            onClick={onSend}
            disabled={!canSend}
            aria-label="Send question"
            className="flex size-8 cursor-pointer items-center justify-center rounded-lg bg-primary text-primary-fg hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ArrowUp className="size-4" />
          </button>
        )}
      </div>
    </div>
  )
}
