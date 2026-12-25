import { nextMockCardId } from './card-ids'
import fixtures from '../../../backend/tests/fixtures/apk/fixtures.json'
import type { ApprovalRecord, Artifact, Receipt, Revocation } from '@/types/phase-two'
import type { Card, Device, Environment, Job, Me, Project, ReleaseRequest, Role } from '@/types/phase-one'

const id = (index: number) => `00000000-0000-4000-8000-${String(index).padStart(12, '0')}`
const now = Math.floor(Date.now() / 1000)

export const projects: Project[] = [
  { id: id(101), name: 'P1-Demo' },
  { id: id(102), name: 'P2-Other' },
]
const [first, second] = projects

const readActions = ['project.read', 'history.export', 'diagnostics.read'] as const
const roleActions: Record<Role, Me['system_capabilities']> = {
  DEVELOPER: ['artifact.upload', 'artifact.archive_own', 'request.manage_own', 'diagnostics.create'],
  APPROVER: ['request.review', 'deployment.prepare', 'deployment.run_own', 'diagnostics.create'],
}

export function refreshAccess(user: Me) {
  user.system_capabilities = user.is_admin && user.active ? [
    'admin.users', 'admin.projects', 'admin.environments', 'admin.cards',
    'admin.release_control', 'admin.audit', 'admin.emergency_revoke', 'admin.mark_unknown',
  ] : []
  user.projects = projects.flatMap((project) => {
    const roles = user.memberships.filter((item) => item.project_id === project.id).map((item) => item.role)
    if (!user.is_admin && !roles.length) return []
    return [{ project_id: project.id, project_name: project.name, roles,
      capabilities: user.active ? [...new Set([...readActions, ...roles.flatMap((role) => roleActions[role])])] : [] }]
  })
  return user
}

function mockUser(index: number, username: string, is_admin: boolean, roles: [Project, Role][]): Me {
  return refreshAccess({
    projects: [], system_capabilities: [], card_activation_required: false,
    id: id(index), username, active: true, is_admin,
    memberships: roles.map(([project, role]) => ({ project_id: project.id, project_name: project.name, role })),
  })
}

export const accounts = [
  mockUser(1, 'admin', true, []),
  mockUser(2, 'dev1', false, [[first, 'DEVELOPER']]),
  mockUser(3, 'appr1', false, [[first, 'APPROVER']]),
  mockUser(4, 'appr2', false, [[first, 'APPROVER']]),
  mockUser(5, 'dev_appr', false, [[first, 'DEVELOPER'], [first, 'APPROVER']]),
  mockUser(7, 'multi1', false, [[first, 'DEVELOPER'], [second, 'APPROVER']]),
  mockUser(8, 'admin_appr', true, [[first, 'APPROVER']]),
]
export const mockPassword = import.meta.env.VITE_DEV_SEED_PASSWORD || 'releasepass-demo'

export const environments: Environment[] = projects.map((project, i) => ({
  id: id(201 + i), project_id: project.id, name: 'staging',
}))
export const devices: Device[] = environments.map((environment, i) => ({
  id: id(301 + i), environment_id: environment.id, name: 'Android staging',
  serial: 'emulator-5554', runner_id: id(401 + i),
}))
export const mockRepository = 'TuTu99999/Smart-Card'
export const mockArtifacts = fixtures.filter(({ signing_key }) => signing_key === 'main')
  .map(({ file, package_name, version_name, version_code, size, sha256, certificate_sha256, permissions }, index) => ({
    file,
    artifact: {
      package_name, version_name, version_code, size, sha256, certificate_sha256, permissions,
      id: id(701 + index), project_id: first.id, min_sdk: null, target_sdk: null,
      uploaded_by: accounts[1].id, created_at: now - 3600,
      // Both sample APKs came from GitHub Actions, so reviewers can compare commits.
      ci: { run_id: 9100 + index, run_number: 40 + index, repository: mockRepository,
        run_url: `https://github.com/${mockRepository}/actions/runs/${9100 + index}`,
        commit_sha: (index ? 'd4e5f6a' : 'a1b2c3d').padEnd(40, String(index)), branch: 'main', actor: 'TuTu99999',
        commit_message: index ? 'Thêm màn hình thanh toán' : 'Bản đầu tiên', built_at: now - 3700 },
    } satisfies Artifact,
  }))
const [baseline, proposed] = mockArtifacts
const request: ReleaseRequest = {
  id: id(501), release_id: id(601), project_id: first.id, artifact_id: proposed.artifact.id,
  environment_id: environments[0].id, device_id: devices[0].id, requester_id: accounts[1].id,
  approver_id: accounts[2].id, action: 'RELEASE', reason: 'Bản phát hành staging', status: 'PENDING_APPROVAL',
  revision: 1, approval_round_invalidated: false, target_deployment_id: null, base_deployment_id: null, created_at: now, updated_at: now,
}
export const requests: ReleaseRequest[] = [
  request,
  { ...request, id: id(502), release_id: id(602), status: 'DRAFT', reason: 'Kiểm tra bản mới' },
  { ...request, id: id(503), release_id: id(603), status: 'APPROVED', reason: 'Triển khai bản 1.0.0 trên staging', artifact_id: baseline.artifact.id, approver_id: accounts[3].id, created_at: now - 600 },
  { ...request, id: id(504), release_id: id(604), status: 'APPROVED', reason: 'Triển khai thử bản 1.1.0', created_at: now - 1500, updated_at: now - 1300 },
]

export const installedJob: Job = {
  id: id(801), request_id: requests[2].id, approval_id: id(802), device_id: devices[0].id,
  runner_id: id(401), prepared_by: accounts[3].id, status: 'SUCCEEDED', installed_sha256: baseline.artifact.sha256,
  observed_version_code: '1', prepared_at: now - 120, started_at: now - 90, finished_at: now - 30, reason: null,
}
export const cards: Card[] = [
  ...accounts.filter((account) => account.memberships.some(({ role }) => role === 'APPROVER')),
  ...accounts.filter((account) => !account.memberships.some(({ role }) => role === 'APPROVER') && account.memberships.some(({ role }) => role === 'DEVELOPER')),
]
  .map((account, i) => ({
    id: account.memberships.some(({ role }) => role === 'APPROVER') ? id(900 + i) : nextMockCardId(), owner_id: account.id, status: 'ACTIVE', version: 1, revoked_at: null, revoked_reason: null,
    revocation_synced_to_card_at: null, key_version: 1, fingerprint: 'ef'.repeat(32), key_validity_days: 365,
    pin_validity_days: 180, key_status: i === 0 ? 'EXPIRING' : 'VALID', pin_status: i === 1 ? 'EXPIRING' : 'VALID',
    key_expires_at: now + (i === 0 ? 10 : 300) * 86400, pin_expires_at: now + (i === 1 ? 7 : 150) * 86400,
    pin_changed_at: now - 30 * 86400, last_sign_counter: '12',
  }))

export const previousJob: Job = {
  ...installedJob, id: id(805), request_id: requests[3].id, approval_id: id(806),
  installed_sha256: proposed.artifact.sha256, observed_version_code: proposed.artifact.version_code,
  prepared_at: now - 1200, started_at: now - 1100, finished_at: now - 1000,
}

export const jobs: Job[] = [installedJob, previousJob]

const signedApproval: ApprovalRecord = {
  id: installedJob.approval_id!, request_id: requests[2].id, revision: 1, approver_id: accounts[3].id,
  card_id: cards[1].id, key_version: 1, descriptor_hash: 'ad'.repeat(32), sign_counter: '9007199254740993',
  signature_hex: '3006020101020101', status: 'CONSUMED', issued_at: now - 300, expires_at: now + 86100,
  revoked_reason: null, revoked_by: null, effective: false, effective_reasons: ['APPROVAL_CONSUMED'],
}
export const approvals: ApprovalRecord[] = [
  signedApproval,
  { ...signedApproval, id: id(807), status: 'EXPIRED', expires_at: now - 30,
    effective: false, effective_reasons: ['INVALID_STATE'] },
  { ...signedApproval, id: id(806), request_id: previousJob.request_id, approver_id: accounts[2].id,
    card_id: cards[0].id, issued_at: now - 1300, sign_counter: '11' },
  { ...signedApproval, id: id(803), status: 'REVOKED', issued_at: now - 450,
    revoked_reason: 'Đối chiếu lại bản phát hành', revoked_by: accounts[3].id, effective_reasons: ['APPROVAL_REVOKED'] },
]
export const revocations: Revocation[] = [{
  id: id(804), approval_id: id(803), actor_id: accounts[3].id,
  reason: 'Đối chiếu lại bản phát hành', created_at: now - 400,
}]
export const receipts: Receipt[] = [
  { id: id(1001), card_id: signedApproval.card_id, key_version: signedApproval.key_version,
    descriptor_hash: signedApproval.descriptor_hash, sign_counter: signedApproval.sign_counter,
    signature_hex: signedApproval.signature_hex, archived_at: now - 15 },
  { id: id(1002), card_id: signedApproval.card_id, key_version: 1, descriptor_hash: 'be'.repeat(32),
    sign_counter: '9007199254740992', signature_hex: '3006020102020102', archived_at: now - 45 },
]
