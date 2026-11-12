/**
 * Simulates network latency so loading states are visible and tested in Phase 1.
 * Every mock service awaits this. In Phase 7 the services call the real API instead.
 *
 * FAULT INJECTION (development only): run `simulateFailures(true)` in the browser console and every
 * mock request fails like a dropped connection would. This lets us check that every page shows a
 * helpful error with a "Try again" button instead of spinning forever. `simulateFailures(false)` stops it.
 */
const FAIL_KEY = 'clausewise-simulate-failures'

function failuresOn(): boolean {
  if (!import.meta.env.DEV) return false
  try {
    return sessionStorage.getItem(FAIL_KEY) === '1'
  } catch {
    return false
  }
}

export function setSimulatedFailures(on: boolean) {
  try {
    if (on) sessionStorage.setItem(FAIL_KEY, '1')
    else sessionStorage.removeItem(FAIL_KEY)
  } catch {
    /* ignore */
  }
}

export async function mockDelay(ms = 600): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, ms))
  if (failuresOn()) throw new Error("We couldn't reach the server. Check your connection and try again.")
}
