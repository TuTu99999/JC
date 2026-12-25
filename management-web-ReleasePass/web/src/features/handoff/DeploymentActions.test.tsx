import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { SessionContext } from '@/auth/session-context'
import { accounts, devices, installedJob, projects, requests } from '@/mocks/seed'
import { DeploymentDetail } from './DeploymentActions'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

it('shows a peer approver the prepared job but hides the app handoff', async () => {
  const peer = accounts.find(({ username }) => username === 'appr1')!
  const job = { ...installedJob, status: 'PREPARED' as const }
  vi.stubGlobal('fetch', vi.fn(async (path: string) => Response.json(path.endsWith(job.id)
    ? job : { requests, approvals: [], deployments: [], revocations: [] })))
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  render(<MemoryRouter><QueryClientProvider client={client}>
    <SessionContext.Provider value={{
      signedIn: true, sessionError: null, maintenance: null, maintenanceUntil: 0,
      login: vi.fn(), logout: vi.fn(),
    }}>
      <DeploymentDetail id={job.id} user={peer} projectId={projects[0].id} deviceId={devices[0].id} />
    </SessionContext.Provider>
  </QueryClientProvider></MemoryRouter>)
  expect(await screen.findByRole('region', { name: 'Chi tiết triển khai' })).toBeVisible()
  expect(screen.queryByRole('region', { name: 'Chạy triển khai trên app' })).not.toBeInTheDocument()
})
