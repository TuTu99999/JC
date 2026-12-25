import { apiJson, apiRequest } from '@/api/client'
import { mutationOptions, type MutationIntent } from '@/api/idempotency'
import type { components } from '@/types/generated/api'

type Schemas = components['schemas']
export type CardRecord = Schemas['CardRegistryItem']
export type Enrollment = Schemas['EnrollmentView']
export type Profile = Schemas['ProfileView']
export type ProfileFields = Schemas['ProfileFields']
export type ProfilePhoto = Schemas['ProfilePhotoInput']
export type ProfileChange = Schemas['ProfileChangeView']
export type ProfileChangeInput = Schemas['ProfileChangeInput']
export type EnrollmentInput = Schemas['EnrollmentInput']

const id = encodeURIComponent
export const cardsApi = {
  list: (signal?: AbortSignal) => apiJson<CardRecord[]>('/cards', { signal }),
  profile: (card: string, signal: AbortSignal) => apiJson<Profile>(`/cards/${id(card)}/profile`, { signal, cache: 'no-store' }),
  enroll: (json: EnrollmentInput) => apiJson<Enrollment>('/cards/enrollments', { method: 'POST', json }),
  photo: async (card: string, signal: AbortSignal) =>
    (await apiRequest(`/cards/${id(card)}/profile/photo`, { signal, cache: 'no-store' })).blob(),
  createChange: (card: string, intent: MutationIntent) => apiJson<ProfileChange>(`/cards/${id(card)}/profile-changes`, {
    method: 'POST', ...mutationOptions(intent),
  }),
  change: (change: string, signal: AbortSignal) =>
    apiJson<ProfileChange>(`/profile-changes/${id(change)}`, { signal, cache: 'no-store' }),
  pendingChanges: (card: string, signal: AbortSignal) =>
    apiJson<ProfileChange[]>(`/cards/${id(card)}/profile-changes`, { signal, cache: 'no-store' }),
}
