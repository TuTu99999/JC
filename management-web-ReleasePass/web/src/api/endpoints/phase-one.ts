import { apiJson, apiRequest } from '@/api/client'
import type { Card, Device, DeviceDeployments, Environment, LoginResponse, Me, Project, ReleaseRequest } from '@/types/phase-one'

const segment = encodeURIComponent

export const authApi = {
  login: (username: string, password: string) =>
    apiJson<LoginResponse>('/auth/login', { method: 'POST', authenticated: false, browserSession: true, json: { username, password } }),
  restore: () => apiJson<LoginResponse>('/auth/session', { method: 'POST', authenticated: false, browserSession: true }),
  logout: () => apiRequest('/auth/logout', { method: 'POST', browserSession: true }),
  me: (signal: AbortSignal) => apiJson<Me>('/me', { signal }),
}

export const projectsApi = {
  list: (signal: AbortSignal) => apiJson<Project[]>('/projects', { signal }),
  requests: (id: string, signal: AbortSignal) =>
    apiJson<ReleaseRequest[]>(`/release-requests?${new URLSearchParams({ project_id: id })}`, { signal }),
  request: (id: string, signal: AbortSignal) =>
    apiJson<ReleaseRequest>(`/release-requests/${segment(id)}`, { signal }),
  environments: (id: string, signal: AbortSignal) =>
    apiJson<Environment[]>(`/projects/${segment(id)}/environments`, { signal }),
  devices: (id: string, signal: AbortSignal) =>
    apiJson<Device[]>(`/environments/${segment(id)}/devices`, { signal }),
  deployments: (id: string, signal: AbortSignal) =>
    apiJson<DeviceDeployments>(`/devices/${segment(id)}/deployments`, { signal }),
}

export const cardsApi = {
  notices: (kind: 'key' | 'pin', signal: AbortSignal) => apiJson<Card[]>(`/cards/${kind}-notices`, { signal }),
}
