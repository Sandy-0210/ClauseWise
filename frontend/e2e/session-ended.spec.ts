/**
 * The server ends the session while the app is open (here: "sign out other devices" from a second device). The app
 * must notice on its next request, say why on the sign-in page, and bring the user back to where they were.
 */
import { expect, test } from '@playwright/test'
import { account, signIn } from './helpers.ts'

test('a session ended elsewhere sends you to sign in and back to the same page', async ({ page, playwright }) => {
  const { email, password, contractTitle } = account()
  await signIn(page, '/contracts')
  await expect(page.getByRole('link', { name: contractTitle }).first()).toBeVisible()

  // Device 2 signs in and signs every other device out (this browser's refresh token is revoked on the server).
  const device2 = await playwright.request.newContext({ baseURL: 'http://127.0.0.1:8000' })
  const login = await device2.post('/api/v1/auth/login', { data: { email, password } })
  const { access_token: token } = await login.json()
  const revoked = await device2.post('/api/v1/users/me/sessions/revoke-others', { headers: { Authorization: `Bearer ${token}` } })
  expect((await revoked.json()).revoked).toBeGreaterThanOrEqual(1)

  // This browser's 15-minute access token is still valid; make the next list request look expired so the app has to
  // renew — which the server now refuses (the refusal is real, only the expiry is simulated).
  await page.route('**/api/v1/contracts?**', (route) => route.continue({ headers: { ...route.request().headers(), authorization: 'Bearer expired' } }), { times: 1 })
  await page.getByRole('tab', { name: /^Active/ }).click()

  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByText('Your session ended. Please sign in again.')).toBeVisible()
  await expect(page.getByText('Sign in to continue where you left off.')).toBeVisible()

  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/\/contracts\?status=active$/)
  await expect(page.getByRole('link', { name: contractTitle }).first()).toBeVisible()
  await device2.post('/api/v1/auth/logout', { data: {} }).catch(() => null)
  await device2.dispose()
})
