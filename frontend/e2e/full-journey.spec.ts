/**
 * The whole journey of a new user, on the real stack: sign up → upload a lease → the worker reads and analyses it →
 * look at the analysis → ask the AI (llama3) about it → automatic reminders → a report → delete the account.
 */
import { randomBytes } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'
import { SAMPLES } from './helpers.ts'

test('a new user goes from sign-up to an answered question and deletes the account', async ({ page }) => {
  test.setTimeout(6 * 60_000) // the AI analysis and answer take a minute or two with llama3
  const email = `e2e-journey-${randomBytes(4).toString('hex')}@example.com`
  const password = `E2e-${randomBytes(9).toString('base64url')}-1`
  let deleted = false

  try {
    await test.step('sign up and land on an empty dashboard', async () => {
      await page.goto('/register')
      await page.getByLabel('Full name').fill('Journey Tester')
      await page.getByLabel('Email').fill(email)
      await page.getByLabel('Password', { exact: true }).fill(password)
      await page.getByLabel('Confirm password').fill(password)
      await page.getByRole('checkbox').check()
      await page.getByRole('button', { name: 'Create account' }).click()
      await expect(page).toHaveURL(/\/dashboard$/)
    })

    let contractUrl = ''
    await test.step('upload a lease and wait for the analysis', async () => {
      await page.goto('/upload')
      await page.getByLabel('Choose PDF files to upload').setInputFiles(fileURLToPath(new URL('rental-agreement.pdf', SAMPLES)))
      await expect(page.getByText('Ready', { exact: true })).toBeVisible()
      await page.getByRole('button', { name: 'Upload this file' }).click()
      await expect(page.getByRole('link', { name: /View analysis/ })).toBeVisible({ timeout: 4 * 60_000 })
      await page.getByRole('link', { name: /View analysis/ }).click()
      await expect(page).toHaveURL(/\/contracts\/\d+/)
      contractUrl = page.url()
    })

    await test.step('the analysis shows clauses, risks and a summary', async () => {
      await expect(page.getByRole('tab', { name: /Clauses\s*\d+/ })).toBeVisible()
      const clauses = Number((await page.getByRole('tab', { name: /Clauses/ }).textContent())!.replace(/\D/g, ''))
      expect(clauses).toBeGreaterThan(5)
      await page.getByRole('tab', { name: /Risks/ }).click()
      await expect(page.getByText(/^\d+ open of \d+ risks?$/)).toBeVisible()
      await expect(page.getByText(/not legal advice/).first()).toBeVisible()
    })

    await test.step('ask the AI about the lease and get a cited answer', async () => {
      await page.getByRole('link', { name: /Ask AI/ }).click()
      await expect(page).toHaveURL(/\/assistant\?contract=\d+/)
      await page.getByLabel('Your question').fill('What is the monthly rent?')
      await page.getByRole('button', { name: 'Send question' }).click()
      await expect(page.getByRole('button', { name: 'Source 1' })).toBeVisible({ timeout: 90_000 })
      await expect(page.getByText(/27,000/).first()).toBeVisible()
      await expect(page.getByText('Sources')).toBeVisible()
      await expect(page.getByText('p. 1').first()).toBeVisible()
    })

    await test.step('the analysis created reminders', async () => {
      await page.goto(`${contractUrl}?tab=timeline`)
      await expect(page.getByText(/notice|renew|rent/i).first()).toBeVisible()
      await page.goto('/reminders')
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
      await expect(page.getByText(/Rental Agreement/i).first()).toBeVisible()
    })

    await test.step('generate a contract report', async () => {
      const id = contractUrl.match(/contracts\/(\d+)/)![1]
      await page.goto(`/reports?contract=${id}`)
      await page.getByRole('button', { name: 'Generate report' }).click()
      await expect(page).toHaveURL(/\/reports\/\d+/, { timeout: 30_000 })
      await expect(page.getByText(/not legal advice/i).first()).toBeVisible()
    })

    await test.step('delete the account with the password', async () => {
      await page.goto('/settings?tab=account')
      await page.getByRole('button', { name: 'Delete my account' }).click()
      await page.getByLabel(`Type ${email} to confirm`).fill(email)
      await page.getByLabel('Your password').fill(password)
      await page.getByRole('button', { name: 'Delete permanently' }).click()
      await expect(page).toHaveURL(/\/login$/)
      deleted = true // (that every row, file and vector goes is proved by backend/tests/test_cascades.py)
    })
  } finally {
    // If a step failed before the account was deleted through the page, delete it here, so no test account is left.
    if (!deleted) {
      const login = await page.request.post('/api/v1/auth/login', { data: { email, password } })
      if (login.ok()) {
        const { access_token: token } = await login.json()
        await page.request.delete('/api/v1/users/me', { data: { confirm_email: email, password }, headers: { Authorization: `Bearer ${token}` } })
      }
    }
  }
})
