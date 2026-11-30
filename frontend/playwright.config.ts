import { defineConfig, devices } from '@playwright/test'

/**
 * Step 8.8 — end-to-end tests: the real app in a real browser against the full stack (API, MySQL, worker, ChromaDB,
 * Ollama), nothing faked unless a test says so. Run: `npm run test:e2e` with the backend services running (README).
 * The browser is the Google Chrome installed on this machine (`channel: 'chrome'`), opened with its own empty
 * temporary profile — never yours. Accounts are throw-away ones, deleted at the end (e2e/global-teardown.ts).
 */
export default defineConfig({
  testDir: 'e2e',
  timeout: 90_000,
  expect: { timeout: 10_000 },
  workers: 1, // one shared account and the per-IP rate limits: run one test at a time
  retries: 0,
  reporter: [['list']],
  outputDir: 'test-results',
  globalSetup: './e2e/global-setup.ts',
  globalTeardown: './e2e/global-teardown.ts',
  use: { baseURL: 'http://localhost:5173', channel: 'chrome', trace: 'retain-on-failure', screenshot: 'only-on-failure' },
  projects: [
    { name: 'desktop', testIgnore: /mobile\.spec/, use: { ...devices['Desktop Chrome'], channel: 'chrome' } },
    { name: 'mobile', testMatch: /mobile\.spec/, use: { channel: 'chrome', viewport: { width: 375, height: 812 }, isMobile: true, hasTouch: true } },
  ],
  webServer: { command: 'npm run dev', url: 'http://localhost:5173', reuseExistingServer: true, timeout: 60_000 },
})
