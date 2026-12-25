import { apiJson, apiRequest } from '@/api/client'
import { mutationOptions, type MutationIntent } from '@/api/idempotency'
import type { components } from '@/types/generated/api'

export type DiagnosticCase = components['schemas']['CaseView']
export type DiagnosticPage = components['schemas']['CasePage']
export type DiagnosticEvidence = components['schemas']['EvidenceView']
export type DiagnosticContext = components['schemas']['CaseContext']
const segment = encodeURIComponent
export const diagnosticApi = {
  list: (deployment: string, page: number, signal: AbortSignal) =>
    apiJson<DiagnosticPage>(`/deployments/${segment(deployment)}/diagnostic-cases?offset=${page * 10}&limit=10`, { signal }),
  get: (id: string, signal: AbortSignal) => apiJson<DiagnosticCase>(`/diagnostic-cases/${segment(id)}`, { signal }),
  create: (deployment: string, intent: MutationIntent) =>
    apiJson<DiagnosticCase>(`/deployments/${segment(deployment)}/diagnostic-cases`, { method: 'POST', ...mutationOptions(intent) }),
  cancel: (id: string, intent: MutationIntent) =>
    apiJson<DiagnosticCase>(`/diagnostic-cases/${segment(id)}/cancel`, { method: 'POST', ...mutationOptions(intent) }),
  evidence: (id: string, page: number, signal: AbortSignal) =>
    apiJson<components['schemas']['EvidencePage']>(`/diagnostic-cases/${segment(id)}/evidence?offset=${page * 10}&limit=10`, { signal }),
  source: (id: string, source: string, signal: AbortSignal) =>
    apiJson<DiagnosticEvidence>(`/diagnostic-cases/${segment(id)}/evidence/${segment(source)}`, { signal }),
  pdf: (item: DiagnosticCase) => apiRequest(`/diagnostic-cases/${segment(item.id)}/report?version=${item.version}&binary=true`,
    { cache: 'no-store', headers: { Accept: 'application/octet-stream' } }),
}
