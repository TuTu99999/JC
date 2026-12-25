import { apiJson, apiRequest } from '@/api/client'
import type { components } from '@/types/generated/api'

export type Activity = components['schemas']['ActivityView']
export const activityApi = {
  list: (params: URLSearchParams, signal: AbortSignal) =>
    apiJson<components['schemas']['ActivityPage']>(`/me/activity?${params}`, { signal }),
  download: (params: URLSearchParams) => apiRequest(`/me/activity.csv?${params}`),
}
