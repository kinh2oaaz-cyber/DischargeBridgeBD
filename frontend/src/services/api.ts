/**
 * API client for the DischargeBridge BD FastAPI backend.
 *
 * Auth model (see docs/API.md):
 * - the short-lived access token is kept in memory only (never localStorage),
 * - the refresh token is an HttpOnly cookie the browser sends on its own,
 *   so `credentials: 'include'` is required for auth endpoints,
 * - on a 401 the client refreshes once and replays the request.
 */

const rawOrigin = (import.meta.env.VITE_API_ORIGIN as string | undefined) ?? ''

/** Optional cross-origin API origin ('' in development, where Vite proxies /api). */
export const API_ORIGIN = rawOrigin.replace(/\/+$/, '')

/** Prefix an `/api/v1/...` path with the configured API origin. */
export const apiUrl = (path: string): string => `${API_ORIGIN}${path}`

/** Router basename for repository-based deployments ('' locally). */
export const appBasePath = import.meta.env.BASE_URL.replace(/\/$/, '')

const API_PREFIX = '/api/v1'

/** Error thrown for every non-2xx API response. */
export class ApiError extends Error {
  readonly status: number
  readonly code?: string
  readonly fields?: Record<string, string[]>

  constructor(status: number, message: string, code?: string, fields?: Record<string, string[]>) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fields = fields
  }
}

type TokenListener = (token: string | null) => void

let accessToken: string | null = null
let refreshPromise: Promise<string | null> | null = null
const tokenListeners = new Set<TokenListener>()

export function getAccessToken(): string | null {
  return accessToken
}

export function setAccessToken(token: string | null): void {
  accessToken = token
  tokenListeners.forEach((listener) => listener(token))
}

/** Subscribe to token changes (used by AuthContext). Returns an unsubscribe fn. */
export function onAccessTokenChange(listener: TokenListener): () => void {
  tokenListeners.add(listener)
  return () => tokenListeners.delete(listener)
}

interface TokenResponse {
  access_token: string
  token_type: string
  user: unknown
}

/** Exchange the refresh cookie for a new access token (single-flight). */
export async function refreshSession(): Promise<string | null> {
  refreshPromise ??= (async () => {
    try {
      const resp = await fetch(apiUrl(`${API_PREFIX}/auth/refresh`), {
        method: 'POST',
        credentials: 'include',
        headers: { Accept: 'application/json' },
      })
      if (!resp.ok) {
        setAccessToken(null)
        return null
      }
      const body = (await resp.json()) as TokenResponse
      setAccessToken(body.access_token)
      return body.access_token
    } catch {
      setAccessToken(null)
      return null
    } finally {
      refreshPromise = null
    }
  })()
  return refreshPromise
}

export interface RequestOptions extends Omit<RequestInit, 'body'> {
  /** JSON body (serialised automatically) or a FormData instance for uploads. */
  body?: unknown
  /** Skip the automatic refresh-and-replay on 401. */
  noRefresh?: boolean
}

async function parseError(resp: Response): Promise<ApiError> {
  let detail = resp.statusText || 'Request failed'
  let code: string | undefined
  let fields: Record<string, string[]> | undefined
  try {
    const body = await resp.json()
    if (typeof body?.detail === 'string') detail = body.detail
    else if (Array.isArray(body?.detail)) detail = 'Please check the information you entered.'
    code = body?.code
    fields = body?.fields
  } catch {
    /* non-JSON error body */
  }
  return new ApiError(resp.status, detail, code, fields)
}

async function send(path: string, options: RequestOptions, token: string | null): Promise<Response> {
  const { body, noRefresh: _noRefresh, headers, ...rest } = options
  const finalHeaders = new Headers(headers)
  finalHeaders.set('Accept', 'application/json')
  if (token) finalHeaders.set('Authorization', `Bearer ${token}`)

  let payload: BodyInit | undefined
  if (body instanceof FormData) {
    payload = body // the browser sets the multipart boundary
  } else if (body !== undefined) {
    finalHeaders.set('Content-Type', 'application/json')
    payload = JSON.stringify(body)
  }

  return fetch(apiUrl(path), {
    ...rest,
    headers: finalHeaders,
    body: payload,
    credentials: 'include',
  })
}

/** Core request: attaches the token, refreshes once on 401, throws ApiError. */
export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  let token = accessToken
  let resp = await send(path, options, token)

  if (resp.status === 401 && !options.noRefresh && !path.includes('/auth/login')) {
    token = await refreshSession()
    if (token) resp = await send(path, options, token)
  }

  if (!resp.ok) throw await parseError(resp)
  if (resp.status === 204) return undefined as T
  const contentType = resp.headers.get('Content-Type') ?? ''
  if (!contentType.includes('application/json')) return (await resp.text()) as unknown as T
  return (await resp.json()) as T
}

/** Convenience helpers. */
export const api = {
  get: <T>(path: string, options?: RequestOptions) => request<T>(path, { ...options, method: 'GET' }),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: 'POST', body }),
  put: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: 'PUT', body }),
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: 'PATCH', body }),
  delete: <T>(path: string, options?: RequestOptions) => request<T>(path, { ...options, method: 'DELETE' }),
}

/** Trigger a browser download for an authenticated endpoint (blob response). */
export async function downloadFile(path: string, filename: string): Promise<void> {
  const resp = await send(path, { method: 'GET' }, accessToken)
  if (resp.status === 401) {
    const token = await refreshSession()
    if (!token) throw new ApiError(401, 'Session expired. Please sign in again.')
    const retry = await send(path, { method: 'GET' }, token)
    if (!retry.ok) throw await parseError(retry)
    return saveBlob(await retry.blob(), filename)
  }
  if (!resp.ok) throw await parseError(resp)
  saveBlob(await resp.blob(), filename)
}

function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

/**
 * Fetch an authenticated file and open it in a new tab (so the browser's PDF
 * viewer can print it). Falls back to a download when the popup is blocked.
 */
export async function openFile(path: string, fallbackName = 'document.pdf'): Promise<void> {
  const win = window.open('', '_blank')
  try {
    let resp = await send(path, { method: 'GET' }, accessToken)
    if (resp.status === 401) {
      const token = await refreshSession()
      if (token) resp = await send(path, { method: 'GET' }, token)
    }
    if (!resp.ok) throw await parseError(resp)
    const blob = await resp.blob()
    if (win) {
      const url = URL.createObjectURL(blob)
      win.location.href = url
      setTimeout(() => URL.revokeObjectURL(url), 60_000)
    } else {
      saveBlob(blob, fallbackName)
    }
  } catch (err) {
    win?.close()
    throw err
  }
}
