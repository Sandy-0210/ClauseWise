/// <reference types="node" />
/**
 * Step 8.5 — a safety net against stored script text (XSS): React shows text from contracts, the AI and other users
 * as plain text, unless a component bypasses it. This test reads every source file and fails on the ways to bypass it.
 * (Read from disk, not with import.meta.glob '?raw': those imports made the coverage report count every file as one
 * covered line — found in 8.9.)
 */
import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const SRC = fileURLToPath(new URL('..', import.meta.url))
const RAW_HTML = /dangerouslySetInnerHTML|\.innerHTML\s*=|\.outerHTML\s*=|insertAdjacentHTML|document\.write|\beval\(|new Function\(|javascript:/

function sourceFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name)
    if (entry.isDirectory()) return sourceFiles(path)
    return /\.tsx?$/.test(entry.name) && !/\.test\.tsx?$/.test(entry.name) ? [path] : []
  })
}

/** Code only: comments may explain why we DON'T use these. */
const withoutComments = (code: string) => code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/.*$/gm, '$1')

describe('no raw HTML from data', () => {
  it('no component writes HTML, runs text as code or builds javascript: links', () => {
    const files = sourceFiles(SRC)
    expect(files.length).toBeGreaterThan(50)
    const found = files.filter((f) => RAW_HTML.test(withoutComments(readFileSync(f, 'utf8')))).map((f) => relative(SRC, f))
    expect(found).toEqual([])
  })
})
