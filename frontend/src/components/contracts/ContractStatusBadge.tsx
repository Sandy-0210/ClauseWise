import { Badge, type BadgeVariant } from '@/components/ui'
import type { ContractStatus } from '@/types'

const meta: Record<ContractStatus, { label: string; variant: BadgeVariant }> = {
  draft: { label: 'Draft', variant: 'neutral' },
  processing: { label: 'Processing', variant: 'info' },
  active: { label: 'Active', variant: 'success' },
  expiring_soon: { label: 'Expiring soon', variant: 'warning' },
  expired: { label: 'Expired', variant: 'neutral' },
  terminated: { label: 'Terminated', variant: 'neutral' },
  archived: { label: 'Archived', variant: 'neutral' },
}

export function ContractStatusBadge({ status }: { status: ContractStatus }) {
  const { label, variant } = meta[status]
  return (
    <Badge variant={variant} dot>
      {label}
    </Badge>
  )
}
