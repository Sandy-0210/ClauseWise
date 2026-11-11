import { useId } from 'react'
import { motion } from 'framer-motion'
import { cn } from '@/lib/utils'

export interface TabItem {
  value: string
  label: string
  count?: number
}

interface TabsProps {
  tabs: TabItem[]
  value: string
  onChange: (value: string) => void
  className?: string
}

/**
 * Underline tabs. The parent owns which tab is selected ("controlled component").
 * The sliding underline uses framer-motion's layoutId: the same element animates between tabs.
 */
export function Tabs({ tabs, value, onChange, className }: TabsProps) {
  const id = useId()
  return (
    <div role="tablist" className={cn('flex gap-1 overflow-x-auto border-b border-border', className)}>
      {tabs.map((tab) => {
        const active = tab.value === value
        return (
          <button
            key={tab.value}
            role="tab"
            aria-selected={active}
            onClick={() => onChange(tab.value)}
            className={cn(
              'relative flex cursor-pointer items-center gap-2 px-3 py-2.5 text-sm font-medium whitespace-nowrap transition-colors',
              active ? 'text-fg' : 'text-fg-muted hover:text-fg',
            )}
          >
            {tab.label}
            {tab.count !== undefined && (
              <span
                className={cn(
                  'rounded-full px-1.5 text-xs',
                  active ? 'bg-primary-soft text-primary-soft-fg' : 'bg-surface-muted text-fg-subtle',
                )}
              >
                {tab.count}
              </span>
            )}
            {active && (
              <motion.span layoutId={`tab-underline-${id}`} className="absolute inset-x-2 -bottom-px h-0.5 rounded-full bg-primary" />
            )}
          </button>
        )
      })}
    </div>
  )
}
