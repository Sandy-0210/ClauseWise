import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

/**
 * Combine class names safely.
 * - clsx lets us add classes conditionally: cn('p-2', isActive && 'bg-primary')
 * - twMerge resolves Tailwind conflicts: cn('p-2', 'p-4') -> 'p-4'
 * Every component uses this so callers can override styles with a `className` prop.
 */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

/** "Priya Sharma" -> "PS", "Priya S. Rao" -> "PR" (first + last name; used by Avatar). */
export function initials(name: string) {
  const parts = name.trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return '?'
  const first = parts[0]![0]!
  const last = parts.length > 1 ? parts[parts.length - 1]![0]! : ''
  return (first + last).toUpperCase()
}
