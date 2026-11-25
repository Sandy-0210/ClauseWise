/** A phone-sized screen (375 × 812): every page fits without sideways scrolling, and the menu works. */
import { expect, test } from '@playwright/test'
import { account, expectNoSidewaysScroll, signIn } from './helpers.ts'

test('every page fits a phone screen', async ({ page }) => {
  const { contractId } = account()
  await signIn(page, '/dashboard')
  const pages = ['/dashboard', '/contracts', `/contracts/${contractId}`, `/contracts/${contractId}?tab=clauses`, `/contracts/${contractId}?tab=risks`,
    '/documents', '/upload', `/assistant?contract=${contractId}`, '/search', '/risk-analysis', '/reminders', '/reports', '/settings']
  for (const path of pages) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible()
    await page.waitForLoadState('networkidle')
    await test.step(path, () => expectNoSidewaysScroll(page))
  }
})

test('the menu opens, takes you to a page and closes', async ({ page }) => {
  const { contractTitle } = account()
  await signIn(page, '/dashboard')
  await expect(page.getByRole('navigation', { name: 'Main' })).toBeHidden() // the sidebar is folded away on a phone
  await page.getByRole('button', { name: 'Open menu' }).click()
  const menu = page.getByRole('complementary', { name: 'Navigation menu' })
  await expect(menu).toBeVisible()
  await menu.getByRole('link', { name: 'Contracts' }).click()
  await expect(page).toHaveURL(/\/contracts$/)
  await expect(menu).toBeHidden()
  await expect(page.getByRole('link', { name: contractTitle }).first()).toBeVisible() // shown as a card list
})
