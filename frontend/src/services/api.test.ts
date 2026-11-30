/** Step 7.1 — the API client: errors, tokens and the silent refresh. `fetch` is replaced by a fake that records calls. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

type Api = typeof import('./api')

interface Call {
  url: string
  method: string
  headers: Record<string, string>
  body: unknown
}

function jsonResponse(status: number, body: unknown, headers: Record<string, string> = {}) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json', ...headers } })
}

/** A fake fetch: `handler` answers each call; every call is recorded in `calls`. */
function fakeFetch(handler: (call: Call) => Response | Promise<Response>) {
  const calls: Call[] = []
  vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
    const call = { url, method: init.method ?? 'GET', headers: (init.headers ?? {}) as Record<string, string>, body: init.body ? JSON.parse(String(init.body)) : undefined }
    calls.push(call)
    return handler(call)
  })
  return calls
}

let api: Api

/** Wait for a request that must fail and give back what it threw (typed, so tests can read .code / .status). */
async function failure(request: Promise<unknown>) {
  try {
    await request
  } catch (e) {
    return e as InstanceType<Api['ApiError']>
  }
  throw new Error('expected the request to fail')
}
beforeEach(async () => {
  vi.resetModules() // a fresh module = no access token left over from the previous test
  api = await import('./api')
})
afterEach(() => vi.unstubAllGlobals())

describe('requests', () => {
  it('sends JSON with the access token to /api/v1 and builds the query string', async () => {
    const calls = fakeFetch(() => jsonResponse(200, { ok: true }))
    api.setAccessToken('token-1')
    await api.api.post('/contracts', { title: 'Lease' }, { query: { page: 2, search: '', status: ['active', 'expired'] } })
    expect(calls[0]!.url).toBe('/api/v1/contracts?page=2&status=active&status=expired') // empty values are left out
    expect(calls[0]!.headers.Authorization).toBe('Bearer token-1')
    expect(calls[0]!.headers['Content-Type']).toBe('application/json')
    expect(calls[0]!.body).toEqual({ title: 'Lease' })
  })

  it('returns undefined for 204 No Content', async () => {
    fakeFetch(() => new Response(null, { status: 204 }))
    await expect(api.api.delete('/reminders/1')).resolves.toBeUndefined()
  })
})

describe('errors', () => {
  it("turns the API's error shape into an ApiError with field errors in camelCase", async () => {
    fakeFetch(() =>
      jsonResponse(422, { error: { code: 'VALIDATION_ERROR', message: 'Some fields are invalid.', details: [{ field: 'full_name', message: 'Too short' }] } }, { 'X-Request-ID': 'abc' }),
    )
    const err = await failure(api.api.post('/auth/register', {}))
    expect(err).toBeInstanceOf(api.ApiError)
    expect([err.status, err.code, err.message, err.requestId]).toEqual([422, 'VALIDATION_ERROR', 'Some fields are invalid.', 'abc'])
    expect(err.fieldErrors()).toEqual({ fullName: 'Too short' })
  })

  it('explains a server that answers without our JSON (e.g. the proxy when FastAPI is down)', async () => {
    fakeFetch(() => new Response('Bad Gateway', { status: 502 }))
    const err = await failure(api.api.get('/dashboard'))
    expect([err.status, err.code]).toEqual([502, 'SERVER_UNAVAILABLE'])
  })

  it('reports a network failure as NETWORK_ERROR, but lets a cancelled request stay a cancel', async () => {
    vi.stubGlobal('fetch', async () => {
      throw new TypeError('Failed to fetch')
    })
    const err = await failure(api.api.get('/dashboard'))
    expect([err.code, err.message]).toEqual(['NETWORK_ERROR', api.NETWORK_ERROR])

    vi.stubGlobal('fetch', async () => {
      throw new DOMException('aborted', 'AbortError')
    })
    const cancelled = await failure(api.api.get('/dashboard'))
    expect(cancelled.name).toBe('AbortError')
  })
})

describe('an expired access token', () => {
  const expired = () => jsonResponse(401, { error: { code: 'TOKEN_EXPIRED', message: 'Your session expired.' } })

  it('is renewed once with the refresh cookie and the request is repeated', async () => {
    api.setAccessToken('old')
    const calls = fakeFetch((c) => {
      if (c.url.endsWith('/auth/refresh')) return jsonResponse(200, { access_token: 'new', user: { id: 1 } })
      return c.headers.Authorization === 'Bearer new' ? jsonResponse(200, { items: [] }) : expired()
    })
    await expect(api.api.get('/contracts')).resolves.toEqual({ items: [] })
    expect(calls.map((c) => c.url)).toEqual(['/api/v1/contracts', '/api/v1/auth/refresh', '/api/v1/contracts'])
    expect(calls[1]!.body).toBeUndefined() // no token in the body: the browser sends the httpOnly cookie itself
    expect(api.userFromLastRefresh()).toEqual({ id: 1 })
  })

  it('makes requests that fail together share ONE refresh (a second would reuse a rotated token)', async () => {
    api.setAccessToken('old')
    let resolveRefresh!: (r: Response) => void
    const calls = fakeFetch((c) => {
      if (c.url.endsWith('/auth/refresh')) return new Promise<Response>((r) => (resolveRefresh = r))
      return c.headers.Authorization === 'Bearer new' ? jsonResponse(200, {}) : expired()
    })
    const three = Promise.all([api.api.get('/a'), api.api.get('/b'), api.api.get('/c')])
    await vi.waitFor(() => expect(calls.filter((c) => c.url.endsWith('/auth/refresh'))).toHaveLength(1))
    resolveRefresh(jsonResponse(200, { access_token: 'new' }))
    await three
    expect(calls.filter((c) => c.url.endsWith('/auth/refresh'))).toHaveLength(1)
  })

  it('ends the session when the refresh is refused', async () => {
    api.setAccessToken('old')
    fakeFetch((c) => (c.url.endsWith('/auth/refresh') ? jsonResponse(401, { error: { code: 'INVALID_REFRESH_TOKEN', message: 'Your session has ended.' } }) : expired()))
    const ended = vi.fn()
    api.onSessionEnded(ended)
    const err = await failure(api.api.get('/contracts'))
    expect(err.status).toBe(401)
    expect(ended).toHaveBeenCalledOnce()
    expect(api.hasAccessToken()).toBe(false)
  })

  it("doesn't sign the user out when the server is just unreachable", async () => {
    api.setAccessToken('old')
    fakeFetch((c) => (c.url.endsWith('/auth/refresh') ? new Response('Bad Gateway', { status: 502 }) : expired()))
    const ended = vi.fn()
    api.onSessionEnded(ended)
    await api.api.get('/contracts').catch(() => null)
    expect(ended).not.toHaveBeenCalled()
    expect(api.hasAccessToken()).toBe(true)
  })

  it("doesn't sign the user out when renewing is rate-limited (step 8.6)", async () => {
    api.setAccessToken('old')
    const limited = jsonResponse(429, { error: { code: 'RATE_LIMITED', message: 'Too many session renewals from your connection. Please wait 20 seconds and try again.', details: { retry_after_seconds: 20 } } }, { 'Retry-After': '20' })
    fakeFetch((c) => (c.url.endsWith('/auth/refresh') ? limited : expired()))
    const ended = vi.fn()
    api.onSessionEnded(ended)
    expect(await api.refreshSession()).toBe('offline')
    expect(ended).not.toHaveBeenCalled()
    expect(api.hasAccessToken()).toBe(true)
  })

  it('is not retried for requests that must not refresh (e.g. a wrong password at login)', async () => {
    const calls = fakeFetch(() => jsonResponse(401, { error: { code: 'INVALID_CREDENTIALS', message: 'Email or password is incorrect.' } }))
    const err = await failure(api.api.post('/auth/login', {}, { noRefresh: true }))
    expect(err.code).toBe('INVALID_CREDENTIALS')
    expect(calls).toHaveLength(1)
  })
})
