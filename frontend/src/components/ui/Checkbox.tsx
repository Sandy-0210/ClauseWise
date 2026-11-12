import { useEffect, useRef, type InputHTMLAttributes } from 'react'
import { cn } from '@/lib/utils'

interface CheckboxProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> {
  /** Shows a dash: "some, but not all, rows are selected". */
  indeterminate?: boolean
}

/**
 * Native checkbox (keeps keyboard + screen-reader behaviour for free), tinted with our primary colour.
 * `indeterminate` can only be set from JavaScript, hence the ref + effect.
 */
export function Checkbox({ indeterminate = false, className, ...props }: CheckboxProps) {
  const ref = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (ref.current) ref.current.indeterminate = indeterminate
  }, [indeterminate])
  return <input ref={ref} type="checkbox" className={cn('size-4 cursor-pointer rounded accent-primary', className)} {...props} />
}
