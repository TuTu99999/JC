import { http, HttpResponse } from 'msw'
import { authenticated, failure, now, responseHeaders } from './http'

let until = 0

// This switch exists only on the local development worker for acceptance tests.
export const maintenanceHandlers = import.meta.env.DEV ? [
  http.post('/api/mock/maintenance', ({ request }) => authenticated(request, async (user) => {
    if (!user.is_admin) return failure(request, 403, 'FORBIDDEN', 'Cần quyền Admin.')
    const data: unknown = await request.json().catch(() => null)
    if (typeof data !== 'object' || data === null || !('enabled' in data) || typeof data.enabled !== 'boolean') {
      return failure(request, 422, 'VALIDATION_ERROR', 'Thiếu trạng thái bảo trì.')
    }
    until = data.enabled ? now() + 60 : 0
    return new HttpResponse(null, { status: 204, headers: responseHeaders(request) })
  })),
  http.all('/api/*', ({ request }) => {
    const remaining = until - now()
    if (remaining > 0 && !['GET', 'HEAD', 'OPTIONS'].includes(request.method)) {
      return failure(request, 503, 'BACKUP_IN_PROGRESS', 'Hệ thống đang sao lưu.', { 'Retry-After': String(remaining) })
    }
  }),
] : []
