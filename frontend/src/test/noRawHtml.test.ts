/**
 * Step 8.5 — a safety net against stored script text (XSS): React shows text from contracts, the AI and other users
 * as plain text, unless a component bypasses it. This test reads every source file and fails on the ways to bypass it.
 */
import { describe, expect, it } from 'vitest'

// Every .ts / .tsx file under src/, as text (Vite reads them at test time).
const sources = import.meta.glob<string>(['../**/*.{ts,tsx}', '!../**/*.test.{ts,tsx}'], { query: '?raw', import: 'default', eager: true })
const RAW_HTML = /dangerouslySetInnerHTML|\.innerHTML\s*=|\.outerHTML\s*=|insertAdjacentHTML|document\.write|\beval\(|new Function\(|javascript:/

/** Code only: comments may explain why we DON'T use these. */
const withoutComments = (code: string) => code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/.*$/gm, '$1')

describe('no raw HTML from data', () => {
  it('no component writes HTML, runs text as code or builds javascript: links', () => {
    expect(Object.keys(sources).length).toBeGreaterThan(50)
    const found = Object.entries(sources).filter(([, code]) => RAW_HTML.test(withoutComments(code))).map(([file]) => file)
    expect(found).toEqual([])
  })
})
