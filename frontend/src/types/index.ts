/**
 * Shared TypeScript types.
 * These mirror the database design (docs/database-design.md) so that in Phase 7
 * the real API responses drop straight into the same shapes.
 */

export type RiskLevel = 'low' | 'medium' | 'high' | 'critical'

export interface User {
  id: number
  fullName: string
  email: string
  organization?: string
}
