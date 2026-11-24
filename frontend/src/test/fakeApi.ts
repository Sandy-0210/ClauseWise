/**
 * Step 8.4 — a fake `fetch` that plays the API for component tests: the real services and API client run, only the
 * network is replaced. Each call is recorded (path, query, method, body) so a test can check what the screen asked for.
 */
import { vi } from 'vitest'

export interface Call {
  path: string
  query: URLSearchParams
  method: string
  body: Record<string, unknown> | undefined
}

export function json(status: number, body?: unknown): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

export const apiError = (status: number, code: string, message: string, details: unknown = null) => json(status, { error: { code, message, details } })

export function fakeApi(handler: (call: Call) => Response | Promise<Response>): Call[] {
  const calls: Call[] = []
  vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
    const u = new URL(url, 'http://localhost')
    const body = typeof init.body === 'string' ? JSON.parse(init.body) : undefined
    const call = { path: u.pathname.replace(/^\/api\/v1/, ''), query: u.searchParams, method: init.method ?? 'GET', body }
    calls.push(call)
    return handler(call)
  })
  return calls
}
