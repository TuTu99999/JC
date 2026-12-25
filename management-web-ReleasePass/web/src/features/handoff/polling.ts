import { ApiError } from '@/api/client'

export function pollAllowed(error: Error | null) {
  return !(error instanceof ApiError && (error.status === 401 || error.status === 403))
}
