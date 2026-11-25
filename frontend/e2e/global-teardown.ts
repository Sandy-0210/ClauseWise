/** After the tests: delete the shared throw-away account (contracts, files, vectors and all) and its state file. */
import { existsSync, readFileSync, rmSync } from 'node:fs'
import { API, STATE_FILE, type Account } from './helpers.ts'

export default async function globalTeardown() {
  if (!existsSync(STATE_FILE)) return
  const { email, password }: Account = JSON.parse(readFileSync(STATE_FILE, 'utf8'))
  const login = await fetch(`${API}/auth/login`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password }) })
  if (login.ok) {
    const { access_token: token } = await login.json()
    const deleted = await fetch(`${API}/users/me`, {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ confirm_email: email, password }),
    })
    if (!deleted.ok) throw new Error(`Could not delete the e2e account: ${deleted.status} ${await deleted.text()}`)
  }
  rmSync(STATE_FILE)
}
