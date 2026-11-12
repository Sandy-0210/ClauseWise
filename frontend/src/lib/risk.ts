import type { BadgeVariant } from '@/components/ui/Badge'
import type { RiskLevel } from '@/types'

/** One place that decides which colour each risk level uses — reused by badges, cards, and charts. */
export const riskVariant: Record<RiskLevel, BadgeVariant> = {
  low: 'success',
  medium: 'warning',
  high: 'orange',
  critical: 'danger',
}
