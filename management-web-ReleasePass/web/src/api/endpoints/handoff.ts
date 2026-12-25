import { apiJson } from '@/api/client'
import { mutationOptions, type MutationIntent } from '@/api/idempotency'
import type { Job, ReleaseRequest } from '@/types/phase-one'
import type { ApprovalRecord } from '@/types/phase-two'
import type { components } from '@/types/generated/api'
import { PAGE_SIZE } from '@/lib/pagination'

export type SigningChallenge = components['schemas']['ChallengeView']

const segment = encodeURIComponent
export const handoffApi = {
  async inbox(projectId: string, signal: AbortSignal) {
    const filters = new URLSearchParams({ project_id: projectId, assigned_to_me: 'true', limit: '100' })
    filters.append('status', 'PENDING_APPROVAL')
    filters.append('status', 'PARTIALLY_APPROVED')
    const requests: ReleaseRequest[] = []
    while (true) {
      filters.set('offset', String(requests.length))
      const page = await apiJson<components['schemas']['ReleasePage']>(`/v2/release-requests?${filters}`, { signal })
      requests.push(...page.items)
      if (!page.items.length || requests.length >= page.total) return requests
    }
  },
  signingChallenge: (id: string, grouped: boolean, intent: MutationIntent) =>
    apiJson<SigningChallenge>(`${grouped ? '/v2' : ''}/release-requests/${segment(id)}/signing-challenges`,
      { method: 'POST', ...mutationOptions(intent) }),
  revocationChallenge: (id: string, intent: MutationIntent) =>
    apiJson<SigningChallenge>(`/approvals/${segment(id)}/revocation-challenges`,
      { method: 'POST', ...mutationOptions(intent) }),
  reject: (id: string, intent: MutationIntent) =>
    apiJson<ReleaseRequest>(`/release-requests/${segment(id)}/reject`, { method: 'POST', ...mutationOptions(intent) }),
  prepare: (intent: MutationIntent) =>
    apiJson<Job>('/deployments/prepare', { method: 'POST', ...mutationOptions(intent) }),
  deployments: (project: string, mine: boolean, offset: number, signal: AbortSignal, status = '') =>
    apiJson<components['schemas']['DeploymentListItem'][]>(`/deployments?${new URLSearchParams({
      project_id: project, ...(status ? { status } : {}), prepared_by_me: String(mine), offset: String(offset), limit: String(PAGE_SIZE + 1),
    })}`, { signal }),
  deployment: (id: string, signal: AbortSignal) =>
    apiJson<Job>(`/deployments/${segment(id)}`, { signal }),
  revoke: (id: string, reason: string) =>
    apiJson<ApprovalRecord>(`/approvals/${segment(id)}/emergency-revoke`, { method: 'POST', json: { reason } }),
  markUnknown: (id: string, reason: string) =>
    apiJson<Job>(`/deployments/${segment(id)}/mark-unknown`, { method: 'POST', json: { reason } }),
}
