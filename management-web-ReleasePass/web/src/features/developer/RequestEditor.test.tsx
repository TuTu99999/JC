import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { projectsApi } from '@/api/endpoints/phase-one'
import { readApi } from '@/api/endpoints/phase-two'
import { extendedApi } from '@/api/endpoints/phase-six'
import { SessionContext } from '@/auth/session-context'
import { accounts, devices, environments, mockArtifacts, projects } from '@/mocks/seed'
import { RequestEditor } from './RequestEditor'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

it('excludes the requester from approver options and clears a device when the environment changes', async () => {
  const requester = accounts.find((account) => account.username === 'dev_appr')!
  const [project] = projects
  const [staging, other] = environments
  const production = { ...other, name: 'production', project_id: project.id }
  const [stagingDevice] = devices
  const artifact = {
    ...mockArtifacts[0].artifact, version: 1, archived_at: null, archived_by: null, archive_reason: null,
  }
  vi.spyOn(readApi, 'activeArtifacts').mockResolvedValue([artifact])
  vi.spyOn(readApi, 'members').mockResolvedValue([
    { id: requester.id, username: requester.username, display_name: null, roles: ['DEVELOPER', 'APPROVER'] },
    { id: accounts[2].id, username: 'appr1', display_name: null, roles: ['APPROVER'] },
  ])
  vi.spyOn(projectsApi, 'environments').mockResolvedValue([staging, production])
  vi.spyOn(projectsApi, 'devices').mockImplementation(async (environment) => environment === staging.id ? [stagingDevice] : [])
  vi.spyOn(extendedApi, 'control').mockResolvedValue({ project_id: project.id, frozen: false, version: 1, reason: null, changed_at: null, changed_by: null })
  vi.spyOn(extendedApi, 'policy').mockResolvedValue({ project_id: project.id, policy_version: 1, environments: [] })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const user = userEvent.setup()
  render(<QueryClientProvider client={client}>
    <SessionContext.Provider value={{
      signedIn: true, sessionError: null, maintenance: null, maintenanceUntil: 0, login: vi.fn(), logout: vi.fn(),
    }}>
      <RequestEditor projectId={project.id} projectName={project.name} user={requester}
        action={vi.fn()} onSuccess={vi.fn()} onCancel={vi.fn()} />
    </SessionContext.Provider>
  </QueryClientProvider>)

  await user.selectOptions(screen.getByLabelText('Bản APK'), await screen.findByRole('option', { name: /com.releasepass.demo/ }))
  await user.click(screen.getByRole('button', { name: 'Tiếp tục' }))
  const approver = await screen.findByRole('combobox', { name: 'Người duyệt' })
  expect(within(approver).getByRole('option', { name: 'appr1' })).toBeInTheDocument()
  expect(within(approver).queryByRole('option', { name: requester.username })).not.toBeInTheDocument()
  const environment = screen.getByLabelText('Môi trường')
  await user.selectOptions(environment, staging.id)
  const device = screen.getByLabelText('Thiết bị')
  await user.selectOptions(device, await within(device).findByRole('option', { name: /Android staging/ }))
  expect(device).toHaveValue(stagingDevice.id)
  await user.selectOptions(environment, production.id)
  expect(await screen.findByText(/Liên hệ Admin/)).toBeVisible()
  expect(device).toHaveValue('')
  await user.selectOptions(environment, staging.id)
  await within(device).findByRole('option', { name: /Android staging/ })
  expect(device).toHaveValue('')
  client.clear()
})
