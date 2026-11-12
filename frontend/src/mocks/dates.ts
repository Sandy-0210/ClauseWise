/**
 * Mock dates are written as "N days from today" so the demo data never goes stale:
 * "expires in 12 days" is still true next month.
 */
export function daysFromNow(days: number): string {
  const d = new Date()
  d.setHours(12, 0, 0, 0)
  d.setDate(d.getDate() + days)
  return d.toISOString().slice(0, 10) // "YYYY-MM-DD"
}

/** Same idea with a time of day, for activity timestamps. */
export function hoursAgo(hours: number): string {
  return new Date(Date.now() - hours * 3_600_000).toISOString()
}
