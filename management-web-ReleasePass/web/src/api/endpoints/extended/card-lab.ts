import { apiJson, apiRequest } from '@/api/client'
import type { Profile, ProfileFields, ProfilePhoto } from '../cards'
import { isMockMode } from '@/config/features'

// ASSUMPTION: Enrollment profile staging and Oracle metadata are dev fixtures until a real contract exists.
export type InitialProfile = ProfileFields & { employee_code: string; photo: ProfilePhoto | null }
export type LabCardProfile = { profile: Profile; oracle_name: string }
export type LabEnrollmentResult = { profile_saved: boolean; photo_status: 'saved' | 'failed' | 'omitted'; oracle_name: string }

const id = encodeURIComponent
export const cardLabApi = {
  profile: (card: string, signal: AbortSignal) =>
    apiJson<LabCardProfile>(`/mock-bridge/cards/${id(card)}/profile`, { signal, cache: 'no-store' }),
  stage: async (operation: string, json: InitialProfile) => {
    if (isMockMode) return apiRequest(`/mock-bridge/enrollments/${id(operation)}/profile`, { method: 'PUT', json })
    await apiRequest(`/oracle/cards/enrollments/${id(operation)}/prepare`, { method: 'POST' })
    return apiRequest(`/oracle/cards/enrollments/${id(operation)}/profile`, { method: 'POST',
      headers: { 'Idempotency-Key': crypto.randomUUID() }, json: {
        ...json, email: json.email ?? '', department: json.department ?? '', job_title: json.job_title ?? '',
        photo: json.photo ? { mime_type: json.photo.content_type, image_base64: json.photo.data_base64 } : null,
      } })
  },
  result: (operation: string, signal: AbortSignal) =>
    apiJson<LabEnrollmentResult>(`/mock-bridge/enrollments/${id(operation)}/result`, { signal }),
  authorizeConsent: (change: string) =>
    apiRequest(`/mock-bridge/profile-changes/${id(change)}/authorize`, { method: 'POST' }),
}
