import type { RiskLevel } from '@/types'
import { riskVariant } from '@/lib/risk'
import { Badge } from './Badge'

const labels: Record<RiskLevel, string> = {
  low: 'Low risk',
  medium: 'Medium risk',
  high: 'High risk',
  critical: 'Critical',
}

export function RiskBadge({ level, short = false }: { level: RiskLevel; short?: boolean }) {
  return (
    <Badge variant={riskVariant[level]} dot>
      {short ? level[0]!.toUpperCase() + level.slice(1) : labels[level]}
    </Badge>
  )
}
