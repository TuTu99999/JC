import { cleanup, render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/client'
import { adminApi } from '@/api/endpoints/admin'
import { projectsApi } from '@/api/endpoints/phase-one'
import { readApi } from '@/api/endpoints/phase-two'
import type { Job, ReleaseRequest } from '@/types/phase-one'
import type { Artifact, History } from '@/types/phase-two'
import { ProjectOverview } from './ProjectOverview'
import { currentJob, overviewHistory } from './project-overview'

const project = { id: 'p', name: 'Project One' }
const request = (id: string, status: ReleaseRequest['status'], project_id = 'p') => ({ id, project_id, status, artifact_id: id,
  requester_id: 'u', action: 'RELEASE', created_at: 10, updated_at: 20 } as ReleaseRequest)
const job = (id: string, request_id: string, prepared_at: number, status: Job['status'] = 'SUCCEEDED') => ({
  id, request_id, prepared_at, status, device_id: 'd', runner_id: 'runner', prepared_by: 'u', approval_id: null,
  installed_sha256: null, observed_version_code: '9007199254740993', started_at: prepared_at + 1, finished_at: prepared_at + 2, reason: null,
} satisfies Job)
const data: History = { requests: [request('old', 'APPROVED'), request('new', 'PENDING_APPROVAL')], approvals: [], revocations: [],
  deployments: [job('installed', 'old', 30), job('failed', 'new', 60, 'FAILED')] }

beforeEach(() => {
  vi.spyOn(readApi, 'members').mockResolvedValue([{ id: 'u', username: 'tu', display_name: null, roles: ['DEVELOPER', 'APPROVER'] }])
  vi.spyOn(readApi, 'history').mockResolvedValue(data)
  vi.spyOn(adminApi, 'policy').mockResolvedValue({ package_name: 'com.project.one', certificate_sha256: 'aa'.repeat(32), version: 1 })
  vi.spyOn(projectsApi, 'environments').mockResolvedValue([{ id: 'e', project_id: 'p', name: 'Testing' }])
  vi.spyOn(projectsApi, 'devices').mockResolvedValue([{ id: 'd', environment_id: 'e', name: 'Pixel', runner_id: null, serial: 'emulator-1' }])
  vi.spyOn(projectsApi, 'deployments').mockResolvedValue({ current_deployment_id: 'installed', jobs: data.deployments })
  vi.spyOn(readApi, 'artifact').mockImplementation(async (id) => ({ id, project_id: 'p', version_name: id === 'old' ? '1.0' : '2.0' } as Artifact))
})
afterEach(() => { cleanup(); vi.restoreAllMocks() })
function setup() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  render(<QueryClientProvider client={client}><MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><ProjectOverview project={project} /></MemoryRouter></QueryClientProvider>)
}

it('counts partial approvals, isolates the project and preserves a newer failed deployment', () => {
  const source: History = { ...data, requests: [...data.requests, request('partial', 'PARTIALLY_APPROVED'), request('foreign', 'PENDING_APPROVAL', 'other')],
    deployments: [...data.deployments, job('foreign-job', 'foreign', 999)] }
  const summary = overviewHistory(source, 'p')
  expect(summary.pending).toBe(2)
  expect(summary.latest?.id).toBe('failed')
  expect(summary.events).toHaveLength(2)
  expect(summary.events.every((event) => !event.id.includes('foreign'))).toBe(true)
  expect(source.deployments[0].id).toBe('installed')
})

it('uses the declared current pointer and never guesses from the last successful job', () => {
  expect(currentJob({ current_deployment_id: null, jobs: data.deployments })).toBeUndefined()
  expect(currentJob({ current_deployment_id: 'failed', jobs: data.deployments })).toBeUndefined()
  expect(currentJob({ current_deployment_id: 'installed', jobs: [job('newer-success', 'new', 500), ...data.deployments] })?.id).toBe('installed')
})

it('shows installed and latest versions separately and counts a dual-role member once', async () => {
  setup()
  const installed = within(screen.getByRole('article', { name: 'Bản đang cài' }))
  expect(await installed.findByText('1.0', { exact: true })).toBeVisible()
  const latest = within(screen.getByRole('region', { name: 'Bản phát hành gần nhất' }))
  expect(await latest.findByText('Project One · 2.0')).toBeVisible()
  expect(latest.getByText('Thất bại', { exact: true })).toBeVisible()
  const members = within(screen.getByRole('article', { name: 'Thành viên' }))
  expect(await members.findByText('1', { exact: true })).toBeVisible()
  expect(members.getByText('1 Developer · 1 Approver')).toBeVisible()
})

it('does not label an old success as installed when the current pointer is empty', async () => {
  vi.mocked(projectsApi.deployments).mockResolvedValue({ current_deployment_id: null, jobs: data.deployments })
  setup()
  const installed = within(screen.getByRole('article', { name: 'Bản đang cài' }))
  expect(await installed.findByText('Chưa triển khai')).toBeVisible()
  expect(installed.queryByText('1.0', { exact: true })).not.toBeInTheDocument()
})

it('shows unavailable instead of a false zero when member and history requests fail', async () => {
  vi.mocked(readApi.members).mockRejectedValue(new ApiError(500, 'HTTP_ERROR', 'Unavailable'))
  vi.mocked(readApi.history).mockRejectedValue(new ApiError(500, 'HTTP_ERROR', 'Unavailable'))
  setup()
  for (const name of ['Thành viên', 'Chờ duyệt']) {
    const card = within(screen.getByRole('article', { name }))
    expect(await card.findByText('Chưa tải được')).toBeVisible()
    expect(card.queryByText('0', { exact: true })).not.toBeInTheDocument()
  }
})

it('summarizes multiple device installations without inventing one project-wide version', async () => {
  vi.mocked(projectsApi.devices).mockResolvedValue([
    { id: 'd', environment_id: 'e', name: 'Pixel', runner_id: null, serial: 'emulator-1' },
    { id: 'd2', environment_id: 'e', name: 'Tablet', runner_id: null, serial: 'emulator-2' },
  ])
  vi.mocked(projectsApi.deployments).mockImplementation(async (id) => ({ current_deployment_id: id === 'd' ? 'installed' : null, jobs: data.deployments }))
  setup()
  const installed = within(screen.getByRole('article', { name: 'Bản đang cài' }))
  expect(await installed.findByText('1/2')).toBeVisible()
  expect(installed.getByText('thiết bị có bản cài')).toBeVisible()
  expect(installed.queryByText('1.0', { exact: true })).not.toBeInTheDocument()
})
