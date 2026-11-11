/**
 * Simulates network latency so loading states are visible and tested in Phase 1.
 * Every mock service awaits this. In Phase 7 the services call the real API instead.
 */
export function mockDelay(ms = 600): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}
