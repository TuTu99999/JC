import { apiJson, apiRequest } from '@/api/client'
import type { Card } from '@/types/phase-one'
import type { ApprovalRecord, Artifact, History, Member, ReceiptPage } from '@/types/phase-two'

import type { components } from '@/types/generated/api'

const segment = encodeURIComponent

export const readApi = {
  artifacts: (projectId: string, signal: AbortSignal) =>
    apiJson<Artifact[]>(`/artifacts?${new URLSearchParams({ project_id: projectId })}`, { signal }),
  projectArtifacts: (projectId: string, includeArchived: boolean, offset: number, limit: number, signal: AbortSignal) =>
    apiJson<components['schemas']['ArtifactArchiveView'][]>(
      `/projects/${segment(projectId)}/artifacts?${new URLSearchParams({
        include_archived: String(includeArchived), offset: String(offset), limit: String(limit),
      })}`, { signal }),
  async activeArtifacts(projectId: string, signal: AbortSignal) {
    const limit = 100
    const artifacts: components['schemas']['ArtifactArchiveView'][] = []
    for (let offset = 0; ; offset += limit) {
      const page = await readApi.projectArtifacts(projectId, false, offset, limit, signal)
      artifacts.push(...page)
      if (page.length < limit) return artifacts
    }
  },
  artifact: (id: string, signal: AbortSignal) => apiJson<Artifact>(`/artifacts/${segment(id)}`, { signal }),
  downloadArtifact: (id: string) => apiRequest(`/artifacts/${segment(id)}/download`),
  members: (projectId: string, signal: AbortSignal) =>
    apiJson<Member[]>(`/projects/${segment(projectId)}/members`, { signal }),
  approvals: (requestId: string, signal: AbortSignal) =>
    apiJson<ApprovalRecord[]>(`/release-requests/${segment(requestId)}/approvals`, { signal }),
  history: (projectId: string, signal: AbortSignal) =>
    apiJson<History>(`/projects/${segment(projectId)}/history`, { signal }),
  downloadHistory: (projectId: string) => apiRequest(`/projects/${segment(projectId)}/history.csv`),
  cards: (signal: AbortSignal) => apiJson<Card[]>('/me/cards', { signal }),
  receipts: (offset: number, limit: number, signal: AbortSignal) =>
    apiJson<ReceiptPage>(`/me/receipt-archives?${new URLSearchParams({
      offset: String(offset), limit: String(limit),
    })}`, { signal }),
}
