import { HttpResponse } from 'msw'
import type { ZodError } from 'zod'
import type { ApiErrorCode } from '@/types'
import type { Me } from '@/types/phase-one'
import { projects, refreshAccess } from './seed'

export const sessions = new Map<string, { user: Me; expires: number }>()
export const now = () => Math.floor(Date.now() / 1000)

export function responseHeaders(request: Request, extra?: HeadersInit) {
  const incoming = request.headers.get('X-Correlation-ID') ?? ''
  const headers = new Headers(extra)
  headers.set('X-Correlation-ID', /^[A-Za-z0-9._-]{1,128}$/.test(incoming) ? incoming : crypto.randomUUID())
  return headers
}

export function failure(request: Request, status: number, code: ApiErrorCode, message: string, extra?: HeadersInit, fieldErrors: { field: string; message: string }[] = []) {
  return HttpResponse.json({ error: { code, message, details: {}, field_errors: fieldErrors } },
    { status, headers: responseHeaders(request, extra) })
}

export function token(request: Request) {
  return request.headers.get('Authorization')?.match(/^Bearer (\S+)$/)?.[1] ?? ''
}

export function authenticated(request: Request, resolve: (user: Me) => Response | Promise<Response>) {
  const session = sessions.get(token(request))
  if (!session?.user.active || session.expires <= now()) {
    sessions.delete(token(request))
    return failure(request, 401, 'AUTH_INVALID', 'Phiên không hợp lệ.')
  }
  return resolve(refreshAccess(session.user))
}

export function canRead(user: Me, projectId: string) {
  return user.is_admin || user.memberships.some((item) => item.project_id === projectId)
}

export function projectResponse(request: Request, projectId: string, data: () => unknown) {
  return authenticated(request, (user) => {
    if (!canRead(user, projectId)) return failure(request, 403, 'FORBIDDEN', 'Không có quyền đọc dự án.')
    const result = projects.some(({ id }) => id === projectId) ? data() : undefined
    return result === undefined ? failure(request, 404, 'NOT_FOUND', 'Không tìm thấy dữ liệu.')
      : HttpResponse.json(result, { headers: responseHeaders(request) })
  })
}

const idempotency = new Map<string, { hash: string; response?: Response }>()

export async function digest(bytes: ArrayBuffer) {
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)),
    (byte) => byte.toString(16).padStart(2, '0')).join('')
}

export async function mutation(request: Request, user: Me, route: string, apply: (bytes: ArrayBuffer) => Response | Promise<Response>) {
  const key = request.headers.get('Idempotency-Key')
  if (!key || !/^[!-~]{8,128}$/.test(key)) {
    return failure(request, 400, 'IDEMPOTENCY_KEY_REQUIRED', 'Thiếu Idempotency-Key hợp lệ.')
  }
  const scope = JSON.stringify([user.id, request.method, route, key])
  const url = new URL(request.url)
  const bytes = await request.arrayBuffer()
  const hash = JSON.stringify([url.pathname, url.search, request.headers.get('Content-Type'), await digest(bytes)])
  const previous = idempotency.get(scope)
  if (previous) {
    if (previous.hash !== hash) return failure(request, 409, 'IDEMPOTENCY_KEY_CONFLICT', 'Key đã dùng với dữ liệu khác.')
    if (!previous.response) return failure(request, 409, 'IDEMPOTENCY_IN_PROGRESS', 'Yêu cầu đang được xử lý.')
    const response = previous.response.clone()
    return new HttpResponse(response.body, { status: response.status, headers: responseHeaders(request, response.headers) })
  }
  const record: { hash: string; response?: Response } = { hash }
  idempotency.set(scope, record)
  try {
    const response = await apply(bytes)
    if (response.ok) record.response = response.clone()
    return response
  } finally {
    if (!record.response) idempotency.delete(scope)
  }
}

export function readableJson(bytes: ArrayBuffer): unknown {
  try {
    return JSON.parse(new TextDecoder().decode(bytes)) as unknown
  } catch {
    return null
  }
}

export function invalidFields(request: Request, error: ZodError) {
  return failure(request, 422, 'VALIDATION_ERROR', 'Dữ liệu không hợp lệ.', undefined,
    error.issues.map((issue) => ({ field: issue.path.join('.'), message: issue.message })))
}

export function invalidField(request: Request, field: string, message: string) {
  return failure(request, 422, 'VALIDATION_ERROR', 'Dữ liệu không hợp lệ.', undefined, [{ field, message }])
}

