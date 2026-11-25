/**
 * A service goes away while you work. Stopping the real API or Ollama would also stop them for everything else on
 * this machine, so the browser is told to answer the way the proxy / API do when that happens (page.route). The
 * screens must say what's wrong, keep you signed in, and recover with "Try again".
 */
import { expect, test } from '@playwright/test'
import { account, signIn } from './helpers.ts'

test('the API down: each page says so, you stay signed in, Try again recovers', async ({ page }) => {
  const { contractTitle } = account()
  await signIn(page, '/dashboard')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()

  // What the Vite proxy answers when FastAPI isn't running.
  await page.route('**/api/v1/contracts?**', (route) => route.fulfill({ status: 502, body: 'Bad Gateway' }))
  await page.getByRole('link', { name: 'All Contracts' }).first().click()
  await expect(page.getByRole('heading', { name: "Couldn't load contracts" })).toBeVisible()
  await expect(page.getByText('The server is having trouble right now. Please try again in a moment.')).toBeVisible()
  await expect(page.getByRole('navigation', { name: 'Main' })).toBeVisible() // still signed in

  await page.unroute('**/api/v1/contracts?**')
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('link', { name: contractTitle }).first()).toBeVisible()
})

test('the AI model down: the reason is shown and the question is given back', async ({ page }) => {
  const { contractId } = account()
  await signIn(page, `/assistant?contract=${contractId}`)
  // The API's answer when Ollama isn't running (app/rag/llm.py → LLM_UNAVAILABLE, 503).
  await page.route('**/messages/stream', (route) =>
    route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ error: { code: 'LLM_UNAVAILABLE', message: "The AI model isn't running. Start it with: ollama serve", details: null } }) }),
  )
  const question = 'When is each payment due?'
  await page.getByLabel('Your question').fill(question)
  await page.getByRole('button', { name: 'Send question' }).click()
  await expect(page.getByText("The AI model isn't running.", { exact: false })).toBeVisible()
  await expect(page.getByLabel('Your question')).toHaveValue(question) // nothing the user typed is lost
})
