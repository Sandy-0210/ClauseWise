import type { User } from '@/types'

/** Logged-in user used until real authentication arrives in Phase 7. */
export const mockUser: User = {
  id: 1,
  fullName: 'Priya Sharma',
  email: 'priya.sharma@example.com',
  organization: 'Sharma Design Studio',
}

export interface MockNotification {
  id: number
  title: string
  time: string
  unread: boolean
}

export const mockNotifications: MockNotification[] = [
  { id: 1, title: 'Office Lease renewal notice due in 12 days', time: '2h ago', unread: true },
  { id: 2, title: 'Analysis complete: Vendor MSA – CloudNine', time: '5h ago', unread: true },
  { id: 3, title: '2 high risks found in Freelance Agreement', time: 'Yesterday', unread: false },
]
