import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { accounts, approvals, cards, devices, mockArtifacts, requests } from '@/mocks/seed'
import type { ApprovalGroup, Comparison, Verification } from '@/types/extended'
import type { DeviceDeployments } from '@/types/phase-one'
import { SigningResult } from './SigningResult'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const request = { ...requests[0], status: 'APPROVED' as const }
const user = accounts.find(({ id }) => id === request.approver_id)!
const approval = { ...approvals[0], request_id: request.id, revision: request.revision,
  approver_id: user.id, card_id: cards[0].id, status: 'ISSUED' as const, effective: true,
  issued_at: Math.floor(Date.now() / 1000) - 30, expires_at: Math.floor(Date.now() / 1000) + 3600 }
const artifact = mockArtifacts.find(({ artifact }) => artifact.id === request.artifact_id)!.artifact
const comparison: Comparison = { proposed: artifact, baseline: null, base_deployment_id: null,
  comparison_version: 'ac'.repeat(32), permissions_added: [], permissions_removed: [], policy_warnings: [] }
const verified: Verification = {
  signature_valid: { ok: true, reason: null }, descriptor_matches_request: { ok: true, reason: null },
  artifact_hash_valid: { ok: true, reason: null }, quorum_met: { ok: true, reason: null },
  card_key_pin_valid: { ok: true, reason: null }, approval_status: { ok: true, reason: null },
  project_frozen: { ok: true, reason: null }, checked_at: Math.floor(Date.now() / 1000), can_deploy: true,
  evidence: [{ descriptor: { domain: 'releasepass.v1', action: request.action, challenge_id: 'challenge', nonce: 'nonce',
    request_id: request.id, revision: request.revision, project_id: request.project_id,
    environment_id: request.environment_id, device_id: request.device_id, artifact_id: artifact.id,
    artifact_sha256: artifact.sha256, package_name: artifact.package_name, version_code: artifact.version_code,
    certificate_sha256: artifact.certificate_sha256, base_deployment_id: null, approver_user_id: user.id,
    card_id: approval.card_id, key_version: approval.key_version, expires_at: approval.expires_at },
    descriptor_hash: approval.descriptor_hash, artifact_sha256: artifact.sha256, key_version: approval.key_version,
    fingerprint: cards[0].fingerprint, sign_counter: approval.sign_counter, signature_hex: approval.signature_hex }],
}
const group: ApprovalGroup = { id: 'group', request_id: request.id, revision: request.revision, required_count: 2,
  signed_count: 1, policy_hash: 'policy', status: 'PARTIALLY_APPROVED', effective: false, effective_reasons: [],
  members: [{ approver_id: user.id, approval_id: approval.id, expires_at: approval.expires_at }] }

type Props = Parameters<typeof SigningResult>[0]
function setup(props: Partial<Props> = {}, result: Verification | 'offline' = structuredClone(verified), jobs: DeviceDeployments['jobs'] | 'offline' = []) {
  let currentResult = result
  const fetch = vi.fn(async (path: string) => {
    if (path.endsWith('/verification')) {
      if (currentResult === 'offline') throw new TypeError('Network unavailable')
      return Response.json(currentResult)
    }
    if (jobs === 'offline') throw new TypeError('Network unavailable')
    return Response.json({ jobs, current_deployment_id: null })
  })
  vi.stubGlobal('fetch', fetch)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  const onRefresh = vi.fn()
  render(<QueryClientProvider client={client}><MemoryRouter>
    <SigningResult request={request} user={user} approval={approval} device={devices[0]} comparison={comparison}
      groupError={false} blocked="" readingResult={false} ownerNameFor={() => 'Người duyệt demo'} onRefresh={onRefresh} {...props} />
  </MemoryRouter></QueryClientProvider>)
  return { client, fetch, onRefresh, setResult: (next: typeof result) => { currentResult = next } }
}

it('shows verified signing separately from installation and passes the exact approval to deployment preparation', async () => {
  setup()
  await screen.findByRole('heading', { name: 'Ký duyệt thành công' })
  const prepare = await screen.findByRole('link', { name: 'Chuẩn bị triển khai' })
  expect(new URL(prepare.getAttribute('href')!, 'http://localhost').searchParams.get('approval')).toBe(approval.id)
  expect(screen.getByText('Chữ ký hợp lệ')).toBeVisible()
  expect(screen.getByText('Chờ triển khai')).toBeVisible()
  expect(screen.getByText('Người duyệt demo')).toBeVisible()
  expect(screen.getByText(artifact.package_name)).toBeVisible()
  expect(screen.getByRole('link', { name: 'Xem bằng chứng' })).toHaveAttribute('href', `/requests/${request.id}/verification`)
  expect(screen.queryByText(/cài đặt thành công/i)).not.toBeInTheDocument()
})

it('shows the rejected backend state without querying a signature or inventing a signer', () => {
  const { fetch } = setup({ request: { ...request, status: 'REJECTED' }, approval: undefined })
  expect(screen.getByRole('heading', { name: 'Đã từ chối yêu cầu' })).toBeVisible()
  expect(screen.getByRole('link', { name: 'Về hàng chờ' })).toHaveAttribute('href', '/approvals/inbox')
  expect(screen.queryByText('Người ký')).not.toBeInTheDocument()
  expect(screen.queryByText('Chữ ký hợp lệ')).not.toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Chuẩn bị triển khai' })).not.toBeInTheDocument()
  expect(fetch).not.toHaveBeenCalled()
})

it.each([
  ['signature_valid', 'Chưa có bằng chứng chữ ký hợp lệ'],
  ['descriptor_matches_request', 'Nội dung đã ký không khớp'],
  ['artifact_hash_valid', 'Tệp APK không khớp'],
  ['quorum_met', 'Đang chờ những người duyệt'],
  ['card_key_pin_valid', 'không còn hiệu lực'],
  ['approval_status', 'Lượt duyệt không còn hiệu lực'],
  ['project_frozen', 'Dự án đang khóa'],
] as const)('blocks deployment when the backend %s check fails', async (check, reason) => {
  setup({}, { ...verified, can_deploy: false, [check]: { ok: false, reason: 'Blocked' } })
  await screen.findByText(new RegExp(reason))
  expect(screen.getByText('Chưa đủ điều kiện triển khai')).toBeVisible()
  expect(screen.queryByRole('link', { name: 'Chuẩn bị triển khai' })).not.toBeInTheDocument()
  if (check === 'signature_valid') expect(screen.queryByRole('heading', { name: 'Ký duyệt thành công' })).not.toBeInTheDocument()
  else expect(screen.getByText('Chữ ký hợp lệ')).toBeVisible()
})

it.each(['REVOKED', 'EXPIRED', 'CONSUMED', 'INVALIDATED'] as const)('never offers deployment for a %s approval even if verification is stale', async (status) => {
  setup({ approval: { ...approval, status, effective: false } })
  await screen.findByText('Chữ ký hợp lệ')
  expect(screen.queryByRole('heading', { name: 'Ký duyệt thành công' })).not.toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Chuẩn bị triển khai' })).not.toBeInTheDocument()
})

it.each(['descriptor_hash', 'signature_hex', 'sign_counter', 'key_version'] as const)('does not claim success for evidence with a different %s', async (field) => {
  const result = structuredClone(verified)
  Object.assign(result.evidence[0], { [field]: field === 'key_version' ? 99 : 'different' })
  setup({}, result)
  await screen.findByRole('heading', { name: 'Chưa xác thực được chữ ký' })
  expect(screen.queryByText('Chữ ký hợp lệ')).not.toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Chuẩn bị triển khai' })).not.toBeInTheDocument()
})

it('keeps a partial quorum signed but blocked and uses the group ID once all signatures are effective', async () => {
  const partial = { ...verified, can_deploy: false, quorum_met: { ok: false, reason: 'Missing' } }
  setup({ request: { ...request, status: 'PARTIALLY_APPROVED', approval_group_id: group.id }, group }, partial)
  await screen.findByRole('heading', { name: 'Ký duyệt thành công' })
  expect(screen.getByText('1/2 người đã ký')).toBeVisible()
  expect(screen.getByText('Chưa đủ điều kiện triển khai')).toBeVisible()
  expect(screen.queryByRole('link', { name: 'Chuẩn bị triển khai' })).not.toBeInTheDocument()
  cleanup()
  setup({ request: { ...request, approval_group_id: group.id }, group: { ...group, status: 'APPROVED', effective: true, signed_count: 2 } })
  const prepare = await screen.findByRole('link', { name: 'Chuẩn bị triển khai' })
  expect(new URL(prepare.getAttribute('href')!, 'http://localhost').searchParams.get('approval')).toBe(group.id)
})

it.each(['card_id', 'approver_user_id', 'request_id', 'revision'] as const)('rejects evidence for a different descriptor %s', async (field) => {
  const result = structuredClone(verified)
  Object.assign(result.evidence[0].descriptor, { [field]: field === 'revision' ? request.revision + 1 : 'other' })
  setup({}, result)
  await screen.findByRole('heading', { name: 'Chưa xác thực được chữ ký' })
  expect(screen.queryByText('Chữ ký hợp lệ')).not.toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Chuẩn bị triển khai' })).not.toBeInTheDocument()
})

it('shows the signed version instead of a changed proposed APK', async () => {
  setup({ comparison: { ...comparison, proposed: { ...artifact, sha256: 'new-hash', version_name: 'Changed proposal' } } },
    { ...verified, can_deploy: false, descriptor_matches_request: { ok: false, reason: 'Changed' } })
  await screen.findByText('Nội dung đã ký không khớp yêu cầu hiện tại.')
  expect(screen.queryByText(/Changed proposal/)).not.toBeInTheDocument()
  expect(screen.getByText(`#${artifact.version_code}`)).toBeVisible()
})

it('shows unknown result after an unconfirmed bridge completion without granting deployment', () => {
  const { onRefresh } = setup({ approval: undefined })
  expect(screen.getByRole('heading', { name: 'Chưa xác thực được chữ ký' })).toBeVisible()
  expect(screen.queryByRole('link', { name: 'Chuẩn bị triển khai' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Đọc lại kết quả' }))
  expect(onRefresh).toHaveBeenCalledOnce()
})

it.each(['request-invalidated', 'approval-ineffective', 'other-group-request', 'group-invalidated'] as const)('blocks a known %s state even when verification has not caught up', async (state) => {
  const completeGroup = { ...group, status: 'APPROVED' as const, effective: true, signed_count: 2 }
  const props: Partial<Props> = { request: { ...request, approval_group_id: group.id }, group: completeGroup }
  if (state === 'request-invalidated') props.request = { ...props.request!, approval_round_invalidated: true }
  if (state === 'approval-ineffective') props.approval = { ...approval, effective: false }
  if (state === 'other-group-request') props.group = { ...completeGroup, request_id: 'other' }
  if (state === 'group-invalidated') props.group = { ...completeGroup, status: 'INVALIDATED' }
  const { client } = setup(props)
  await screen.findByText('Chữ ký hợp lệ')
  await waitFor(() => expect(client.isFetching()).toBe(0))
  expect(screen.queryByRole('link', { name: 'Chuẩn bị triển khai' })).not.toBeInTheDocument()
})

it('removes cached success and the deployment action when re-verification fails', async () => {
  const { client, setResult } = setup()
  await screen.findByRole('link', { name: 'Chuẩn bị triển khai' })
  setResult('offline')
  await client.invalidateQueries({ queryKey: ['verification', request.id] })
  await screen.findByText('Chưa kết nối được máy chủ để kiểm chứng.')
  expect(screen.queryByText('Chữ ký hợp lệ')).not.toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Chuẩn bị triển khai' })).not.toBeInTheDocument()
})

it.each(['busy', 'offline', 'no-runner', 'no-permission', 'frozen', 'group-error', 'expired'] as const)('keeps valid signing distinct from %s deployment constraints', async (state) => {
  const props: Partial<Props> = state === 'no-runner' ? { device: { ...devices[0], runner_id: null } }
    : state === 'no-permission' ? { user: { ...user, projects: [] } }
      : state === 'frozen' ? { blocked: 'Dự án đang khóa phát hành.' }
        : state === 'group-error' ? { request: { ...request, approval_group_id: group.id }, group, groupError: true }
          : state === 'expired' ? { approval: { ...approval, expires_at: 1 } } : {}
  const jobs = state === 'offline' ? 'offline' : state === 'busy' ? [{ id: 'busy', status: 'UNKNOWN' }] as DeviceDeployments['jobs'] : []
  const { client } = setup(props, verified, jobs)
  await screen.findByText('Chữ ký hợp lệ')
  await waitFor(() => expect(client.isFetching()).toBe(0))
  expect(screen.getByText('Chưa đủ điều kiện triển khai')).toBeVisible()
  expect(screen.queryByRole('link', { name: 'Chuẩn bị triển khai' })).not.toBeInTheDocument()
})
