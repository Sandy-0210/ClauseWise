/**
 * Before the tests: check the backend is running, then make ONE throw-away account with one analysed contract
 * (uploaded through the API, processed by the real worker). Its email and generated password go to e2e/.state/
 * (git-ignored) so the tests can sign in; global-teardown.ts deletes the account.
 */
import { randomBytes } from 'node:crypto'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { API, SAMPLES, STATE_FILE, type Account } from './helpers.ts'

async function call(path: string, init: RequestInit = {}) {
  const response = await fetch(API + path, init)
  if (!response.ok) throw new Error(`${init.method ?? 'GET'} ${path} → ${response.status} ${await response.text()}`)
  return response.status === 204 ? null : response.json()
}

export default async function globalSetup() {
  try {
    await call('/health')
  } catch {
    throw new Error('The API is not running on http://127.0.0.1:8000 — start MySQL, ChromaDB, the API and the worker first (README).')
  }
  const email = `e2e-${randomBytes(4).toString('hex')}@example.com`
  const password = `E2e-${randomBytes(9).toString('base64url')}-1`
  await call('/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ full_name: 'E2E Shared', email, password }) })
  const { access_token: token } = await call('/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password }) })
  const auth = { Authorization: `Bearer ${token}` }

  const form = new FormData()
  form.append('file', new Blob([readFileSync(new URL('service-agreement-mixed.pdf', SAMPLES))], { type: 'application/pdf' }), 'service-agreement-mixed.pdf')
  form.append('title', 'E2E Service Agreement')
  const { document_id: documentId, contract_id: contractId } = await call('/documents/upload', { method: 'POST', headers: auth, body: form })
  // The worker reads, indexes and analyses it (about a minute with llama3).
  for (let waited = 0; ; waited += 2) {
    const status = await call(`/documents/${documentId}/status`, { headers: auth })
    if (status.status === 'completed') break
    if (status.status === 'failed') throw new Error(`The sample failed to process: ${status.error_message}`)
    if (waited > 240) throw new Error('The sample was not processed within 4 minutes — is the worker running?')
    await new Promise((r) => setTimeout(r, 2000))
  }
  mkdirSync(new URL('.', STATE_FILE), { recursive: true })
  const state: Account = { email, password, contractId, contractTitle: 'E2E Service Agreement' }
  writeFileSync(STATE_FILE, JSON.stringify(state), { mode: 0o600 })
}
