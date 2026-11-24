/**
 * Step 8.4 — runs before every component test file (*.test.tsx, in jsdom).
 * After each test: remove what was drawn, and put back the real `fetch` and timers, so no test leaks into the next.
 */
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})
