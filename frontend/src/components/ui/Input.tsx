import { forwardRef, useId, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react'
import { ChevronDown } from 'lucide-react'
import { cn } from '@/lib/utils'

const fieldBase =
  'w-full rounded-lg border bg-surface text-sm text-fg placeholder:text-fg-subtle transition-colors ' +
  'focus:outline-none focus:ring-4 focus:ring-primary/15 focus:border-primary ' +
  'disabled:cursor-not-allowed disabled:opacity-60'

interface FieldWrapperProps {
  id: string
  label?: string
  hint?: string
  error?: string
  children: ReactNode
}

/** Label + field + hint/error message. Links them with ids so screen readers announce errors. */
function FieldWrapper({ id, label, hint, error, children }: FieldWrapperProps) {
  return (
    <div className="flex flex-col gap-1.5">
      {label && (
        <label htmlFor={id} className="text-sm font-medium text-fg">
          {label}
        </label>
      )}
      {children}
      {error ? (
        <p id={`${id}-msg`} className="text-xs text-danger-soft-fg" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p id={`${id}-msg`} className="text-xs text-fg-subtle">
          {hint}
        </p>
      ) : null}
    </div>
  )
}

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string
  hint?: string
  error?: string
  leftIcon?: ReactNode
  rightSlot?: ReactNode
}

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { label, hint, error, leftIcon, rightSlot, className, id, ...props },
  ref,
) {
  const autoId = useId()
  const fieldId = id ?? autoId
  return (
    <FieldWrapper id={fieldId} label={label} hint={hint} error={error}>
      <div className="relative">
        {leftIcon && (
          <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-fg-subtle [&>svg]:size-4">
            {leftIcon}
          </span>
        )}
        <input
          ref={ref}
          id={fieldId}
          aria-invalid={!!error || undefined}
          aria-describedby={error || hint ? `${fieldId}-msg` : undefined}
          className={cn(
            fieldBase,
            'h-10 px-3',
            leftIcon && 'pl-9',
            rightSlot && 'pr-10',
            error ? 'border-danger focus:border-danger focus:ring-danger/15' : 'border-border',
            className,
          )}
          {...props}
        />
        {rightSlot && <span className="absolute inset-y-0 right-1 flex items-center">{rightSlot}</span>}
      </div>
    </FieldWrapper>
  )
})

export interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string
  hint?: string
  error?: string
}

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(function Textarea(
  { label, hint, error, className, id, ...props },
  ref,
) {
  const autoId = useId()
  const fieldId = id ?? autoId
  return (
    <FieldWrapper id={fieldId} label={label} hint={hint} error={error}>
      <textarea
        ref={ref}
        id={fieldId}
        aria-invalid={!!error || undefined}
        aria-describedby={error || hint ? `${fieldId}-msg` : undefined}
        className={cn(fieldBase, 'min-h-24 px-3 py-2', error ? 'border-danger' : 'border-border', className)}
        {...props}
      />
    </FieldWrapper>
  )
})

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label?: string
  hint?: string
  error?: string
  options: { value: string; label: string }[]
}

export const Select = forwardRef<HTMLSelectElement, SelectProps>(function Select(
  { label, hint, error, options, className, id, ...props },
  ref,
) {
  const autoId = useId()
  const fieldId = id ?? autoId
  return (
    <FieldWrapper id={fieldId} label={label} hint={hint} error={error}>
      <div className="relative">
        <select
          ref={ref}
          id={fieldId}
          aria-invalid={!!error || undefined}
          className={cn(fieldBase, 'h-10 cursor-pointer appearance-none pr-9 pl-3', error ? 'border-danger' : 'border-border', className)}
          {...props}
        >
          {options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <ChevronDown className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-fg-subtle" aria-hidden />
      </div>
    </FieldWrapper>
  )
})
