/**
 * Step 7.1 — the ONE place the frontend talks HTTP to the ClauseWise API. Every service calls `api.get/post/…`.
 *
 * What it does for every request:
 * - prefixes `/api/v1` (Vite forwards `/api` to FastAPI in development: vite.config.ts);
 * - sends JSON and the access token (`Authorization: Bearer …`);
 * - turns the API's standard error shape `{ error: { code, message, details } }` into an `ApiError`;
 * - when the access token has expired (401), asks for a new one ONCE with the refresh cookie and repeats the request.
 *
 * WHERE THE TOKENS LIVE (decision D10):
 * - access token (15 minutes): only in this module's memory. A reload forgets it; `refreshSession()` gets a new one.
 * - refresh token (8 hours, or 30 days with "Keep me signed in"): an httpOnly cookie set by the API. JavaScript can't
 *   read it at all, so even an injected script can't steal it. The browser sends it only to /api/v1/auth/….
 */

const BASE = '/api/v1'

// ---------- errors ----------

export interface FieldProblem {
  field: string
  message: string
}

/** Any failed request. `code` is the API's machine-readable code (e.g. "EMAIL_TAKEN"), `message` is safe to show. */
export class ApiError extends Error {
  status: number
  code: string
  details: unknown
  requestId: string | null
  constructor(status: number, code: string, message: string, details: unknown = null, requestId: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
    this.requestId = requestId
  }

  /** 422 details as `{ fieldName: message }`, with the API's snake_case names in the frontend's camelCase. */
  fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {}
    if (!Array.isArray(this.details)) return out
    for (const d of this.details as Partial<FieldProblem>[]) {
      if (d && typeof d.field === 'string' && typeof d.message === 'string') out[camel(d.field)] ??= d.message
    }
    return out
  }
}

/** The network itself failed (API down, offline, proxy can't reach FastAPI). */
export const NETWORK_ERROR = "We couldn't reach the server. Check your connection and try again."

// ---------- tokens ----------

let accessToken: string | null = null
/** ok = new access token · ended = the session is over (sign in again) · offline = couldn't ask; nothing changed */
export type RefreshResult = 'ok' | 'ended' | 'offline'
let refreshing: Promise<RefreshResult> | null = null
/** The user that came with the last refresh (lets the app start without an extra GET /auth/me). Raw API shape. */
let lastUser: unknown = null
const sessionEndedListeners = new Set<() => void>()

export function setAccessToken(token: string | null) {
  accessToken = token
}

/** For the one request fetch can't do: an upload with a progress bar (XMLHttpRequest, services/documents.ts). */
export function accessTokenForUpload(): string | null {
  return accessToken
}

export function hasAccessToken() {
  return accessToken !== null
}

/** Called when the session can't be renewed (signed out elsewhere, expired, reused token). Returns an unsubscribe. */
export function onSessionEnded(listener: () => void): () => void {
  sessionEndedListeners.add(listener)
  return () => sessionEndedListeners.delete(listener)
}

/**
 * Get a new access token with the refresh cookie. Several requests may hit an expired token at the same moment;
 * they all wait for ONE refresh (a second refresh would send the already-rotated cookie, which the API treats as
 * a stolen token and ends every session).
 */
export function refreshSession(): Promise<RefreshResult> {
  refreshing ??= (async (): Promise<RefreshResult> => {
    try {
      // 10 s limit: the app waits for this at start-up, and a hung server must not leave a blank page.
      const response = await fetch(`${BASE}/auth/refresh`, { method: 'POST', credentials: 'same-origin', signal: AbortSignal.timeout(10_000) })
      if (response.status === 401) {
        accessToken = null
        return 'ended'
      }
      if (!response.ok) return 'offline' // the API or proxy is down (502/503): not the user's fault, don't sign them out
      const body = await response.json()
      accessToken = body.access_token
      lastUser = body.user ?? null
      return 'ok'
    } catch {
      return 'offline' // no network: keep everything; the next request will try again
    } finally {
      refreshing = null
    }
  })()
  return refreshing
}

export function userFromLastRefresh(): unknown {
  return lastUser
}

// ---------- requests ----------

type Query = Record<string, string | number | boolean | null | undefined | (string | number)[]>

export interface RequestOptions {
  query?: Query
  /** JSON body (objects) or FormData (uploads: the browser sets the multipart boundary itself). */
  body?: unknown
  signal?: AbortSignal
  /** Don't try a refresh on 401 (login, register, refresh itself). */
  noRefresh?: boolean
  headers?: Record<string, string>
}

export function buildUrl(path: string, query?: Query): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value === null || value === undefined || value === '') continue
    if (Array.isArray(value)) value.forEach((v) => params.append(key, String(v)))
    else params.append(key, String(value))
  }
  const qs = params.toString()
  return `${BASE}${path}${qs ? `?${qs}` : ''}`
}

/** Send a request and give back the raw Response (used for downloads and streamed answers). Errors are thrown. */
export async function apiFetch(method: string, path: string, options: RequestOptions = {}): Promise<Response> {
  const send = () => {
    const headers: Record<string, string> = { Accept: 'application/json', ...options.headers }
    let body: BodyInit | undefined
    if (options.body instanceof FormData) body = options.body
    else if (options.body !== undefined) {
      headers['Content-Type'] = 'application/json'
      body = JSON.stringify(options.body)
    }
    if (accessToken) headers.Authorization = `Bearer ${accessToken}`
    return fetch(buildUrl(path, options.query), { method, headers, body, signal: options.signal, credentials: 'same-origin' })
  }

  let response: Response
  try {
    response = await send()
    if (response.status === 401 && !options.noRefresh) {
      const renewed = await refreshSession()
      if (renewed === 'ok') response = await send()
      else if (renewed === 'ended') sessionEndedListeners.forEach((listener) => listener())
    }
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e // the caller cancelled (e.g. Stop)
    throw new ApiError(0, 'NETWORK_ERROR', NETWORK_ERROR)
  }
  if (!response.ok) throw await toApiError(response)
  return response
}

export async function toApiError(response: Response): Promise<ApiError> {
  const requestId = response.headers.get('X-Request-ID')
  try {
    const { error } = await response.json()
    if (error?.code && error?.message) return new ApiError(response.status, error.code, error.message, error.details ?? null, requestId)
  } catch {
    /* not our JSON (e.g. the proxy's own 502 page when FastAPI isn't running) */
  }
  if (response.status >= 500)
    return new ApiError(response.status, 'SERVER_UNAVAILABLE', 'The server is having trouble right now. Please try again in a moment.', null, requestId)
  return new ApiError(response.status, 'HTTP_ERROR', 'Something went wrong. Please try again.', null, requestId)
}

async function json<T>(method: string, path: string, options?: RequestOptions): Promise<T> {
  const response = await apiFetch(method, path, options)
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export const api = {
  get: <T>(path: string, options?: RequestOptions) => json<T>('GET', path, options),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) => json<T>('POST', path, { ...options, body }),
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) => json<T>('PATCH', path, { ...options, body }),
  delete: <T = void>(path: string, body?: unknown, options?: RequestOptions) => json<T>('DELETE', path, { ...options, body }),
}

// ---------- names ----------

/** "full_name" → "fullName". */
export function camel(name: string): string {
  return name.replace(/_([a-z0-9])/g, (_, c: string) => c.toUpperCase())
}
