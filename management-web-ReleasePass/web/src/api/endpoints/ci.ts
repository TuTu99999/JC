import { apiJson, apiRequest } from '@/api/client'
import type { components } from '@/types/generated/api'

export type CiView = components['schemas']['CiView']
export type CiBuild = components['schemas']['CiBuildView']
const base = (projectId: string) => `/projects/${encodeURIComponent(projectId)}/ci`

export const ciApi = {
  get: (projectId: string, signal?: AbortSignal) => apiJson<CiView>(base(projectId), { signal }),
  connect: (projectId: string, body: { repository: string; artifact_name: string; token?: string }) =>
    apiJson<CiView>(base(projectId), { method: 'PUT', json: body }),
  disconnect: async (projectId: string) => { await apiRequest(base(projectId), { method: 'DELETE' }) },
  linkMe: (projectId: string, github_login: string) => apiJson<CiView>(base(projectId) + '/me', { method: 'PUT', json: { github_login } }),
  unlinkMe: (projectId: string) => apiJson<CiView>(base(projectId) + '/me', { method: 'DELETE' }),
  sync: (projectId: string) => apiJson<CiView>(base(projectId) + '/sync', { method: 'POST' }),
}
