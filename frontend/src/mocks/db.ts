import type { Contract, Reminder } from '@/types'
import { mockContracts } from './contracts'
import { mockReminders } from './reminders'

/**
 * A tiny in-memory "database" shared by every mock service.
 * Archiving a contract on the Contracts page is therefore visible on the Dashboard too,
 * just like with the real MySQL database in Phase 7.
 * It resets when the browser reloads — that's expected for mock data.
 */
const favoriteIds = new Set([101, 102, 105])

export const db: { contracts: Contract[]; reminders: Reminder[] } = {
  contracts: mockContracts.map((c) => ({ ...c, isFavorite: favoriteIds.has(c.id) })),
  reminders: [...mockReminders],
}
