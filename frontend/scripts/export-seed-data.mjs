/**
 * Exports the frontend's mock data to backend/seed/sample_data.json, so the database seed
 * (backend/scripts/seed.py) uses EXACTLY the data the Phase 1 screens show.
 *
 * Run from the frontend folder:   node scripts/export-seed-data.mjs
 *
 * How: Vite loads the real TypeScript mock modules (with the "@/…" import aliases) inside Node,
 * we call the same functions the pages call, and write the result as JSON.
 *
 * Dates: the mocks are written as "N days from today". We record `exportedOn`, and the seed shifts
 * every date by (seed day − export day), so "expires in 12 days" stays true whenever you seed.
 *
 * Never exported: passwords and sessions.
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

const here = dirname(fileURLToPath(import.meta.url))
const frontendDir = resolve(here, '..')
const outFile = resolve(frontendDir, '../backend/seed/sample_data.json')

const vite = await createServer({ root: frontendDir, server: { middlewareMode: true }, appType: 'custom', logLevel: 'error' })
try {
  const load = (path) => vite.ssrLoadModule(path)
  const { db } = await load('/src/mocks/db.ts')
  const { mockUser } = await load('/src/mocks/user.ts')
  const { mockActivity } = await load('/src/mocks/activity.ts')
  const { analysisFor } = await load('/src/services/contractDetails.ts')
  const chat = await load('/src/services/chat.ts')
  const reports = await load('/src/services/reports.ts')

  // Seed chats and reports the same way the pages do on first use.
  await chat.listSessions()
  await reports.listReports()

  const today = new Date()
  today.setHours(12, 0, 0, 0)

  const data = {
    exportedOn: today.toISOString().slice(0, 10),
    exportedAt: new Date().toISOString(),
    source: 'frontend/src/mocks (Phase 1)',
    user: { fullName: mockUser.fullName, email: mockUser.email, organization: mockUser.organization },
    settings: db.settings,
    contracts: db.contracts.map((c) => ({ ...c, analysis: analysisFor(c) })),
    reminders: db.reminders,
    activity: mockActivity,
    chatSessions: db.chatSessions,
    reports: db.reports,
  }

  const json = JSON.stringify(data, null, 2)
  if (/password/i.test(JSON.stringify({ user: data.user, settings: data.settings }))) throw new Error('Refusing to export a password field')

  mkdirSync(dirname(outFile), { recursive: true })
  writeFileSync(outFile, json + '\n')
  console.log(`Wrote ${outFile}`)
  console.log(
    `  ${data.contracts.length} contracts, ${data.reminders.length} reminders, ${data.activity.length} activity, ` +
      `${data.chatSessions.length} chats, ${data.reports.length} reports — ${(json.length / 1024).toFixed(0)} KB`,
  )
} finally {
  await vite.close()
}
