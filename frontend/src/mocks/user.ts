import type { User } from '@/types'

/**
 * DEV-ONLY demo password for the mock login and "change password" form (Phases 1–6).
 * Never a real credential: Phase 3 replaces it with bcrypt-hashed passwords in MySQL.
 */
export const DEMO_PASSWORD = 'ClauseWise@2026'

/** Logged-in user used until real authentication arrives in Phase 7. */
export const mockUser: User = {
  id: 1,
  fullName: 'Priya Sharma',
  email: 'priya.sharma@example.com',
  organization: 'Sharma Design Studio',
}
