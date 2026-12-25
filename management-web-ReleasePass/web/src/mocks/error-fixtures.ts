import { http } from 'msw'
import type { ApiErrorCode } from '@/types'
import { authenticated, failure } from './http'

export const extendedErrorCodes = [
  'QUOTA_INSUFFICIENT', 'QUOTA_RECONCILIATION_REQUIRED', 'GRANT_EXPIRED', 'GRANT_CANCELLED',
  'GRANT_ALREADY_ACCEPTED', 'QUORUM_NOT_MET', 'APPROVAL_GROUP_INVALID', 'PROJECT_FROZEN',
  'COMPARISON_STALE', 'PHOTO_TOO_LARGE', 'CARD_UPGRADE_REQUIRED',
] as const satisfies readonly ApiErrorCode[]

export const extendedErrorHandlers = import.meta.env.DEV ? [
  http.get('/api/mock/extended-errors/:code', ({ request, params }) => authenticated(request, () => {
    const code = extendedErrorCodes.find((item) => item === params.code)
    return code ? failure(request, code === 'PHOTO_TOO_LARGE' ? 413 : 409, code, 'Lỗi nghiệp vụ mô phỏng.')
      : failure(request, 404, 'NOT_FOUND', 'Mẫu lỗi không tồn tại.')
  })),
] : []
