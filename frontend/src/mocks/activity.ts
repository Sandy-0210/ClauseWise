import type { Activity } from '@/types'
import { hoursAgo } from './dates'

export const mockActivity: Activity[] = [
  { id: 1, action: 'uploaded', message: 'Uploaded Vendor Agreement — PrintHaus', contractId: 115, createdAt: hoursAgo(0.3) },
  { id: 2, action: 'risk_found', message: '4 risks found in CloudNine MSA, including uncapped liability', contractId: 102, createdAt: hoursAgo(5) },
  { id: 3, action: 'analyzed', message: 'Analysis complete: Master Services Agreement — CloudNine Hosting', contractId: 102, createdAt: hoursAgo(5.2) },
  { id: 4, action: 'reminder_created', message: 'Reminder created: Give notice or lease auto-renews', contractId: 101, createdAt: hoursAgo(26) },
  { id: 5, action: 'chat', message: 'Asked the assistant: "What is the notice period for the office lease?"', contractId: 101, createdAt: hoursAgo(28) },
  { id: 6, action: 'report_generated', message: 'Generated report for Freelance Agreement — Arjun Mehta', contractId: 103, createdAt: hoursAgo(50) },
]
