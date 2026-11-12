import { useRef, useState, type DragEvent } from 'react'
import { FileUp } from 'lucide-react'
import { cn } from '@/lib/utils'

interface Props {
  onFiles: (files: File[]) => void
  disabled?: boolean
  compact?: boolean
}

/**
 * Drag-and-drop area that is also a normal file picker.
 * - The real <input type="file"> is visually hidden but still reachable, so keyboard and
 *   screen-reader users can use it (the whole box is a <label> for it).
 * - Drag events: we must call preventDefault() on dragover, or the browser opens the PDF instead.
 * - dragenter/dragleave fire for every child element, so we count them to know when the
 *   pointer really left the box (otherwise the highlight flickers).
 */
export function Dropzone({ onFiles, disabled = false, compact = false }: Props) {
  const [dragging, setDragging] = useState(false)
  const depth = useRef(0)
  const inputRef = useRef<HTMLInputElement>(null)

  const onDragEnter = (e: DragEvent) => {
    e.preventDefault()
    depth.current += 1
    setDragging(true)
  }
  const onDragLeave = (e: DragEvent) => {
    e.preventDefault()
    depth.current -= 1
    if (depth.current <= 0) setDragging(false)
  }
  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    depth.current = 0
    setDragging(false)
    if (disabled) return
    const files = [...e.dataTransfer.files]
    if (files.length) onFiles(files)
  }

  return (
    <label
      onDragEnter={onDragEnter}
      onDragOver={(e) => e.preventDefault()}
      onDragLeave={onDragLeave}
      onDrop={onDrop}
      className={cn(
        'group flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed text-center transition-colors focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-primary',
        compact ? 'gap-2 px-6 py-6' : 'gap-3 px-6 py-12',
        dragging ? 'border-primary bg-primary-soft/60' : 'border-border-strong bg-surface hover:border-primary/60 hover:bg-surface-muted/50',
        disabled && 'pointer-events-none opacity-50',
      )}
    >
      <span className={cn('flex items-center justify-center rounded-2xl bg-primary-soft text-primary-soft-fg transition-transform group-hover:scale-105', compact ? 'size-10' : 'size-14', dragging && 'scale-110')}>
        <FileUp className={compact ? 'size-5' : 'size-7'} aria-hidden />
      </span>
      <div>
        <p className="font-medium text-fg">{dragging ? 'Drop to add' : compact ? 'Add more files' : 'Drag & drop contract PDFs here'}</p>
        <p className="mt-0.5 text-sm text-fg-muted">
          or <span className="font-medium text-primary group-hover:underline">browse your files</span>
          {!compact && ' · PDF up to 20 MB · up to 10 files'}
        </p>
      </div>
      <input
        ref={inputRef}
        type="file"
        accept="application/pdf,.pdf"
        multiple
        disabled={disabled}
        className="sr-only"
        aria-label="Choose PDF files to upload"
        onChange={(e) => {
          const files = [...(e.target.files ?? [])]
          if (files.length) onFiles(files)
          e.target.value = '' // so choosing the same file again still fires onChange
        }}
      />
    </label>
  )
}
