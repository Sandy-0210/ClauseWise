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

/** "Priya Sharma" -> "PS" (used by Avatar). */
export function initials(name: string) {
  return name
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]!.toUpperCase())
    .join('')
}
