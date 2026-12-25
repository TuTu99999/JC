import type { components } from '@/types/generated/api'
import { apiJson } from '@/api/client'
import { mutationOptions, type MutationIntent } from '@/api/idempotency'
import { uploadTransport } from '@/api/upload-transport'
import type { ReleaseRequest } from '@/types/phase-one'
import type { Artifact } from '@/types/phase-two'

export type RequestAction = 'submit' | 'withdraw' | 'resubmit'

export const developerApi = {
  request: (id: string) => apiJson<ReleaseRequest>(`/release-requests/${encodeURIComponent(id)}`),
  prepareSubmission: (id: string, intent: MutationIntent) =>
    apiJson<components['schemas']['SubmissionChallengeView']>(`/release-requests/${encodeURIComponent(id)}/submission-challenges`,
      { method: 'POST', ...mutationOptions(intent) }),
  requests: (projectId: string, status: string | string[], q: string, offset: number, limit: number, signal: AbortSignal, mine = false) => {
    const filters = new URLSearchParams({ project_id: projectId, offset: String(offset), limit: String(limit) })
    for (const value of typeof status === 'string' ? [status] : status) {
      if (value) filters.append('status', value)
    }
    if (mine) filters.set('mine', 'true')
    if (q) filters.set('q', q)
    return apiJson<components['schemas']['ReleasePage']>('/v2/release-requests?' + filters, { signal })
  },
  upload: (projectId: string, intent: MutationIntent, onProgress: (percent: number) => void) =>
    apiJson<Artifact>(`/artifacts?${new URLSearchParams({ project_id: projectId })}`, {
      method: 'POST', ...mutationOptions(intent), transport: uploadTransport(onProgress),
    }),
  archive: (id: string, archived: boolean, intent: MutationIntent) =>
    apiJson<components['schemas']['ArtifactArchiveView']>(`/artifacts/${encodeURIComponent(id)}/${archived ? 'restore' : 'archive'}`,
      { method: 'POST', ...mutationOptions(intent) }),
  create: (intent: MutationIntent) =>
    apiJson<ReleaseRequest>('/release-requests', { method: 'POST', ...mutationOptions(intent) }),
  update: (id: string, intent: MutationIntent) =>
    apiJson<ReleaseRequest>(`/release-requests/${encodeURIComponent(id)}`, { method: 'PUT', ...mutationOptions(intent) }),
  action: (id: string, action: 'withdraw', intent: MutationIntent) =>
    apiJson<ReleaseRequest>(`/release-requests/${encodeURIComponent(id)}/${action}`, { method: 'POST', ...mutationOptions(intent) }),
  rollback: (intent: MutationIntent) =>
    apiJson<ReleaseRequest>('/rollback-requests', { method: 'POST', ...mutationOptions(intent) }),
}
