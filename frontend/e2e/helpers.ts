import { readFileSync } from 'node:fs'
import { expect, type Page } from '@playwright/test'

export const API = 'http://127.0.0.1:8000/api/v1'
export const STATE_FILE = new URL('./.state/account.json', import.meta.url)
export const SAMPLES = new URL('../../backend/samples/', import.meta.url)

/** The shared throw-away account made by global-setup.ts (its password is generated and never printed). */
export interface Account {
  email: string
  password: string
  contractId: number
  contractTitle: string
}

export const account = (): Account => JSON.parse(readFileSync(STATE_FILE, 'utf8'))

/** Sign in the way the app does (refresh token in the httpOnly cookie), then open `path`. */
export async function signIn(page: Page, path = '/dashboard') {
  const { email, password } = account()
  const response = await page.request.post('/api/v1/auth/login', { data: { email, password, remember_me: false, refresh_in_cookie: true } })
  expect(response.status(), await response.text()).toBe(200)
  await page.goto(path)
}

/**
 * Nothing on the page is wider than the screen: no sideways scrolling, and nothing cut off at the edge either (a
 * container with overflow: hidden hides an overflow from the first check, but the content is still clipped).
 * Inside a container that scrolls sideways on purpose (a wide table), sticking out is allowed.
 */
export async function expectNoSidewaysScroll(page: Page) {
  const result = await page.evaluate(() => {
    const screen = window.innerWidth
    const scrollsSideways = (el: Element) => {
      for (let p = el.parentElement; p; p = p.parentElement) if (['auto', 'scroll'].includes(getComputedStyle(p).overflowX)) return true
      return false
    }
    const cutOff = [...document.querySelectorAll('body *')].filter((el) => {
      const box = el.getBoundingClientRect()
      if (box.width === 0 || box.height === 0 || (box.right <= screen + 1 && box.left >= -1)) return false
      return getComputedStyle(el).visibility !== 'hidden' && !scrollsSideways(el)
    })
    const describe = (el: Element) => `${el.tagName.toLowerCase()}.${String(el.className).slice(0, 60)} (${Math.round(el.getBoundingClientRect().right)}px)`
    return { page: document.documentElement.scrollWidth, screen, cutOff: cutOff.slice(0, 5).map(describe) }
  })
  expect(result.page, `page is ${result.page}px wide on a ${result.screen}px screen`).toBeLessThanOrEqual(result.screen)
  expect(result.cutOff, 'elements sticking out past the right edge').toEqual([])
}
