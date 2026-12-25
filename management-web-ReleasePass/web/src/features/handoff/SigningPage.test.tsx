import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { SessionContext } from '@/auth/session-context'
import { accounts, cards, devices, mockArtifacts, projects, requests } from '@/mocks/seed'
import type { Comparison } from '@/types/extended'
import { SigningPage } from './SigningPage'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

it('requires a new APK confirmation after a revision change', async () => {
  const request = requests[0]
  const user = accounts.find(({ id }) => id === request.approver_id)!
  const comparison: Comparison = {
    proposed: mockArtifacts.find(({ artifact }) => artifact.id === request.artifact_id)!.artifact,
    baseline: null, base_deployment_id: null, comparison_version: 'a'.repeat(64),
    permissions_added: [], permissions_removed: [], policy_warnings: [],
  }
  vi.stubGlobal('fetch', vi.fn(async (path: string) => {
    if (path.endsWith('/comparison')) return Response.json(comparison)
    if (path.endsWith('/devices')) return Response.json(devices)
    if (path.endsWith('/cards')) return Response.json(cards)
    if (path.endsWith('/release-control')) return Response.json({ frozen: false })
    return Response.json([])
  }))
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  const view = (revision: number) => <QueryClientProvider client={client}>
    <SessionContext.Provider value={{ signedIn: true, sessionError: null, maintenance: null, maintenanceUntil: 0,
      login: vi.fn(), logout: vi.fn() }}>
      <MemoryRouter>
        <SigningPage request={{ ...request, revision }} user={user} projectName={projects[0].name} />
      </MemoryRouter>
    </SessionContext.Provider>
  </QueryClientProvider>
  const page = render(view(request.revision))
  const checkbox = await screen.findByRole('checkbox', { name: 'Tôi đã kiểm tra APK' })
  await waitFor(() => expect(checkbox).toBeEnabled())
  fireEvent.click(checkbox)
  expect(checkbox).toBeChecked()
  await waitFor(() => expect(screen.getByRole('button', { name: 'Tiếp tục' })).toBeEnabled())

  page.rerender(view(request.revision + 1))
  await waitFor(() => expect(screen.getByRole('checkbox', { name: 'Tôi đã kiểm tra APK' })).toBeEnabled())
  expect(screen.getByRole('checkbox', { name: 'Tôi đã kiểm tra APK' })).not.toBeChecked()
  expect(screen.getByRole('button', { name: 'Tiếp tục' })).toBeDisabled()
})
