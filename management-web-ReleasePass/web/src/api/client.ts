import type { ApiFieldError } from '@/types'
import { memorySession } from '@/auth/session-memory'

const baseUrl = '/api'
let backendReadOnly = false

export function setBackendReadOnly(readOnly: boolean) {
  backendReadOnly = readOnly
}


type ErrorObserver = (error: ApiError, hasSession: boolean) => void
let errorObserver: ErrorObserver | undefined
let backup: { error: ApiError; until: number } | undefined

export function observeApiErrors(observer: ErrorObserver) {
  errorObserver = observer
  return () => { if (errorObserver === observer) errorObserver = undefined }
}

export function setAccessToken(token: string | null) {
  memorySession.token = token
  if (!token) memorySession.expiresAt = 0
}

// The session stays in memory and is sent only to the exact local card frame.
// PIN fields and card operations remain inside that frame.
export function authorizeBridgeFrame(target: Window, origin: string, flow: string, operationId: string) {
  if (!['http://127.0.0.1:8766', 'http://localhost:8766'].includes(origin) || !memorySession.token) return
  target.postMessage({ type: 'releasepass.bridge.authorize', version: 1, flow,
    operation_id: operationId, token: memorySession.token }, origin)
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly fieldErrors: readonly ApiFieldError[] = [],
    readonly correlationId: string | null = null,
    readonly retryAfter: number | null = null,
    readonly details: unknown = undefined,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

function retryAfterSeconds(value: string | null): number | null {
  if (value === null) return null
  if (/^\d+$/.test(value)) {
    const seconds = Number(value)
    return Number.isSafeInteger(seconds) ? seconds : null
  }
  const timestamp = Date.parse(value)
  return Number.isFinite(timestamp) ? Math.max(0, Math.ceil((timestamp - Date.now()) / 1000)) : null
}

function isFieldError(value: unknown): value is ApiFieldError {
  return typeof value === 'object' && value !== null
    && 'field' in value && typeof value.field === 'string'
    && 'message' in value && typeof value.message === 'string'
}

async function responseError(response: Response): Promise<ApiError> {
  const body: unknown = await response.json().catch(() => null)
  const error = typeof body === 'object' && body !== null && 'error' in body ? body.error : null
  const envelope = typeof error === 'object' && error !== null ? error : {}
  return new ApiError(
    response.status,
    'code' in envelope && typeof envelope.code === 'string'
      ? envelope.code : response.status >= 500 ? 'BACKEND_UNAVAILABLE' : 'HTTP_ERROR',
    'message' in envelope && typeof envelope.message === 'string'
      ? envelope.message : 'Yêu cầu không thành công.',
    'field_errors' in envelope && Array.isArray(envelope.field_errors)
      ? envelope.field_errors.filter(isFieldError) : [],
    response.headers.get('X-Correlation-ID'),
    retryAfterSeconds(response.headers.get('Retry-After')),
    'details' in envelope ? envelope.details : undefined,
  )
}

type ApiOptions = Omit<RequestInit, 'credentials' | 'redirect' | 'body'> & {
  body?: BodyInit | null
  json?: unknown
  authenticated?: boolean
  browserSession?: boolean
  transport?: (url: string, init: RequestInit) => Promise<Response>
}

export async function apiRequest(path: string, options: ApiOptions = {}): Promise<Response> {
  if (!path.startsWith('/') || path.startsWith('//')) throw new TypeError('Expected an API path')
  const target = new URL(baseUrl + path, window.location.origin)
  if (!target.pathname.startsWith(baseUrl + '/')) throw new TypeError('Expected an API path')

  const { body, json, authenticated = true, browserSession = false, transport = fetch, ...init } = options
  if (browserSession && !['/auth/login', '/auth/session', '/auth/logout'].includes(path)) throw new TypeError('Unexpected browser session path')
  if (body != null && json !== undefined) throw new TypeError('Supply body or json')
  const method = (init.method ?? 'GET').toUpperCase()
  if (backendReadOnly && authenticated && !['GET', 'HEAD', 'OPTIONS'].includes(method)
    && target.pathname !== '/api/auth/logout') {
    throw new ApiError(0, 'BACKEND_UNAVAILABLE', 'Dịch vụ đang ở chế độ chỉ xem.')
  }
  if (backup && backup.until > Date.now() && !['GET', 'HEAD', 'OPTIONS'].includes(method)
    && target.pathname !== '/api/auth/logout') {
    throw backup.error
  }

  const headers = new Headers(init.headers)
  const requestToken = authenticated ? memorySession.token : null
  headers.delete('Authorization')
  if (requestToken !== null) headers.set('Authorization', `Bearer ${requestToken}`)
  if (json !== undefined) headers.set('Content-Type', 'application/json')
  if (browserSession) headers.set('X-ReleasePass-Browser', '1')

  let response: Response
  try {
    response = await transport(target.pathname + target.search, {
      ...init,
      body: json === undefined ? body : JSON.stringify(json),
      headers,
      credentials: browserSession ? 'same-origin' : 'omit',
      redirect: 'error',
    })
  } catch (cause) {
    if (init.signal?.aborted) throw cause
    throw new ApiError(0, 'BACKEND_UNAVAILABLE', 'Không thể kết nối đến máy chủ.')
  }
  if (!response.ok) {
    const error = await responseError(response)
    if (error.status === 503 && error.code === 'BACKUP_IN_PROGRESS') {
      backup = { error, until: Date.now() + (error.retryAfter ?? 60) * 1000 }
    }
    errorObserver?.(error, requestToken !== null && requestToken === memorySession.token)
    throw error
  }
  return response
}

export async function apiJson<T>(path: string, options?: ApiOptions): Promise<T> {
  const response = await apiRequest(path, options)
  return response.json() as Promise<T>
}
