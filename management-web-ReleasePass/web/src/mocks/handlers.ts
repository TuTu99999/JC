import type { components } from '@/types/generated/api'
import type { CiView } from '@/api/endpoints/ci'
import { activityHandlers } from './activity-handlers'
import { diagnosticHandlers } from './diagnostic-handlers'
import { saveBrowserSession, restoreBrowserSession, clearBrowserSession } from './browser-session'
import { maintenanceHandlers } from './maintenance'
import { extendedErrorHandlers } from './error-fixtures'
import { controlHandlers, freezeError } from './control-handlers'
import { comparisonFor, descriptorFor, signedDescriptors } from './evidence-handlers'
import { approverIds, beginRound, currentDeployment, groupFor, requiredFor } from './release-state'
import { canArchiveArtifact, hasProjectCapability, isAssignedApprover } from '@/auth/permissions'
import { evidenceHandlers } from './evidence-handlers'
import { extendedHandlers } from './extended-handlers'
import { storeMockReceipt, bridgeHandlers, mockCardDisplayName } from './bridge-handlers'
import { adminHandlers, apkPolicies, cardDetailHandler, checkPassword, storePassword } from './admin-handlers'
import { authenticated, canRead, digest, failure, invalidField, invalidFields, mutation, now, projectResponse, readableJson, responseHeaders, sessions, token } from './http'
import type { ApprovalRecord } from '@/types/phase-two'
import { http, HttpResponse } from 'msw'
import { z } from 'zod'
import { cardIdInput } from './card-ids'
import { canCancelApproval, canEditDraft, canEmergencyRevoke, canMarkUnknown, canOpenSigning, canReject, canResubmit, canSign, canSubmit, canWithdraw, hasProjectRole } from '@/auth/permissions'
import { maxApkBytes } from '@/features/developer/validation'
import type { HealthResponse } from '@/types'
import type { Card, Job, Me, ReleaseRequest } from '@/types/phase-one'
import type { SigningChallenge } from '@/api/endpoints/handoff'
import { apkAssets } from './apk-assets'
import { accounts, approvals, cards, devices, environments, mockArtifacts, mockPassword, mockRepository, jobs, projects, receipts, refreshAccess, requests, revocations } from './seed'

type ArchiveFields = Pick<components['schemas']['ArtifactArchiveView'], 'archived_at' | 'archived_by' | 'archive_reason' | 'version'>
const archiveStates = new Map<string, ArchiveFields>()
const archiveState = (id: string): ArchiveFields => archiveStates.get(id) ??
  { archived_at: null, archived_by: null, archive_reason: null, version: 1 }

const attempts = new Map<string, number[]>()

export const handlers = [
  ...diagnosticHandlers,
  http.get('/api/notifications', ({ request }) => {
    return authenticated(request, () => HttpResponse.json({ items: [], unread_count: 0, has_more: false }))
  }),
  ...activityHandlers,
  ...maintenanceHandlers,
  ...adminHandlers,
  ...bridgeHandlers,
  ...extendedHandlers,
  ...evidenceHandlers,
  ...controlHandlers,
  ...extendedErrorHandlers,
  http.get('/api/projects/:id/work-summary', ({ request, params }) => authenticated(request, (user) => {
    const id = String(params.id)
    if (!canRead(user, id)) return failure(request, 403, 'FORBIDDEN', 'Không có quyền đọc dự án.')
    const scoped = requests.filter((item) => item.project_id === id)
    const pending = scoped.filter((item) => canSign(user, item) && !approvals.some((approval) =>
      approval.request_id === item.id && approval.revision === item.revision && approval.approver_id === user.id))
    const projectJobs = jobs.filter((job) => scoped.some((item) => item.id === job.request_id))
    const ownCards = cards.filter((card) => card.owner_id === user.id && card.status === 'ACTIVE')
    const counts: Record<string, number> = {}
    for (const item of scoped.filter((item) => item.requester_id === user.id)) counts[item.status] = (counts[item.status] ?? 0) + 1
    return HttpResponse.json({
      assigned_to_me_pending: pending.length,
      my_requests_by_status: counts,
      deployments: { started: projectJobs.filter((job) => job.status === 'STARTED').length,
        unknown: projectJobs.filter((job) => job.status === 'UNKNOWN').length },
      card_warnings: { key: ownCards.filter((card) => card.key_status !== 'VALID').length,
        pin: ownCards.filter((card) => card.pin_status !== 'VALID').length },
    }, { headers: responseHeaders(request) })
  })),
  http.get('/api/health', ({ request }) =>
    HttpResponse.json<HealthResponse>({ status: 'ok' }, { headers: responseHeaders(request) })),
  http.post('/api/auth/login', async ({ request }) => {
    const body: unknown = await request.json().catch(() => null)
    if (typeof body !== 'object' || body === null || !('username' in body) || typeof body.username !== 'string'
      || !('password' in body) || typeof body.password !== 'string') {
      return failure(request, 422, 'VALIDATION_ERROR', 'Dữ liệu đăng nhập không hợp lệ.')
    }
    const name = body.username
    const windowSeconds = 900
    const timestamp = now()
    const recent = (attempts.get(name) ?? []).filter((at) => at + windowSeconds > timestamp)
    if (recent.length >= 5) {
      return failure(request, 429, 'LOGIN_RATE_LIMITED', 'Thử lại sau.', {
        'Retry-After': String(recent[0] + windowSeconds - timestamp),
      })
    }
    const user = accounts.find((item) => item.username === name && item.active)
    if (!user || !(await checkPassword(user.id, body.password, mockPassword))) {
      attempts.set(name, [...recent, timestamp])
      return failure(request, 401, 'AUTH_INVALID', 'Thông tin đăng nhập không hợp lệ.')
    }
    attempts.delete(name)
    const sessionToken = crypto.randomUUID()
    const expires = timestamp + 28800
    sessions.set(sessionToken, { user, expires })
    await saveBrowserSession(request, { token: sessionToken, expires_at: expires, user })
    return HttpResponse.json({ token: sessionToken, expires_at: expires }, { headers: responseHeaders(request) })
  }),
  http.post('/api/auth/session', async ({ request }) => {
    const saved = await restoreBrowserSession(request)
    if (!saved || saved.expires_at <= now()) return failure(request, 401, 'AUTH_INVALID', 'Phiên không hợp lệ.')
    const current = accounts.find((account) => account.id === saved.user.id)
    if (current && !current.active) return failure(request, 401, 'AUTH_INVALID', 'Phiên không hợp lệ.')
    if (!current) accounts.push(saved.user)
    const user = current ?? saved.user
    sessions.set(saved.token, { user, expires: saved.expires_at })
    return HttpResponse.json({ token: saved.token, expires_at: saved.expires_at }, { headers: responseHeaders(request) })
  }),
  http.post('/api/auth/change-password', ({ request }) => authenticated(request, (user) =>
    mutation(request, user, 'auth.change_password', async (bytes) => {
      const schema = z.object({ current_password: z.string().min(1).max(1024), new_password: z.string().min(10).max(1024) }).strict()
      const payload = schema.safeParse(readableJson(bytes))
      if (!payload.success) return invalidFields(request, payload.error)
      const { current_password: current, new_password: next } = payload.data
      const recent = (attempts.get(user.username) ?? []).filter((at) => at + 900 > now())
      if (recent.length >= 5) return failure(request, 429, 'LOGIN_RATE_LIMITED', 'Thử lại sau.', { 'Retry-After': String(recent[0] + 900 - now()) })
      if (!(await checkPassword(user.id, current, mockPassword))) {
        attempts.set(user.username, [...recent, now()])
        return failure(request, 400, 'PASSWORD_INVALID', 'Mật khẩu hiện tại không đúng.')
      }
      if (current === next) return invalidField(request, 'new_password', 'Mật khẩu mới phải khác mật khẩu hiện tại.')
      await storePassword(user.id, next)
      attempts.delete(user.username)
      for (const [key, session] of sessions) {
        if (session.user.id === user.id && key !== token(request)) sessions.delete(key)
      }
      return new HttpResponse(null, { status: 204, headers: responseHeaders(request) })
    }))),
  http.post('/api/auth/logout', ({ request }) => authenticated(request, async () => {
    sessions.delete(token(request))
    await clearBrowserSession(request)
    return new HttpResponse(null, { status: 204, headers: responseHeaders(request) })
  })),
  http.get('/api/me', ({ request }) => authenticated(request, (user) =>
    HttpResponse.json(user, { headers: responseHeaders(request) }))),
  http.get('/api/projects', ({ request }) => authenticated(request, (user) =>
    HttpResponse.json(projects.filter((project) => canRead(user, project.id)), { headers: responseHeaders(request) }))),
  http.get('/api/v2/release-requests', ({ request }) => authenticated(request, (user) => {
    const params = new URL(request.url).searchParams
    const project = params.get('project_id') ?? ''
    if (!project) return failure(request, 422, 'VALIDATION_ERROR', 'Thiếu project_id.')
    if (!canRead(user, project)) return failure(request, 403, 'FORBIDDEN', 'Không có quyền đọc dự án.')
    const statuses = params.getAll('status')
    const q = params.get('q')?.toLowerCase()
    const offset = Number(params.get('offset') ?? 0)
    const limit = Number(params.get('limit') ?? 50)
    const matches = requests.filter((item) => {
      if (item.project_id !== project || (statuses.length && !statuses.includes(item.status))) return false
      if (params.get('mine') === 'true' && item.requester_id !== user.id) return false
      if (params.get('assigned_to_me') === 'true' && !isAssignedApprover(user, item)) return false
      if (!q) return true
      const artifact = mockArtifacts.find(({ artifact }) => artifact.id === item.artifact_id)?.artifact
      return !!artifact && [artifact.package_name, artifact.version_name, artifact.version_code].some((value) => value.toLowerCase().includes(q))
    }).sort((a, b) => b.created_at - a.created_at || a.id.localeCompare(b.id))
    return HttpResponse.json({ items: matches.slice(offset, offset + limit).map(releaseView), total: matches.length }, { headers: responseHeaders(request) })
  })),
  http.get('/api/release-requests', ({ request }) => {
    const projectId = new URL(request.url).searchParams.get('project_id')
    if (!projectId) return authenticated(request, () => failure(request, 422, 'VALIDATION_ERROR', 'Thiếu project_id.'))
    return projectResponse(request, projectId, () => requests.filter((item) => item.project_id === projectId))
  }),
  http.get('/api/release-requests/:id', ({ request, params }) => {
    const item = requests.find(({ id }) => id === params.id)
    return projectResponse(request, item?.project_id ?? '', () => item && releaseView(item))
  }),
  http.get('/api/projects/:id/environments', ({ request, params }) => {
    const id = String(params.id)
    return projectResponse(request, id, () => environments.filter((item) => item.project_id === id))
  }),
  http.get('/api/environments/:id/devices', ({ request, params }) => {
    const environment = environments.find(({ id }) => id === params.id)
    return projectResponse(request, environment?.project_id ?? '',
      () => environment && devices.filter((item) => item.environment_id === environment.id))
  }),
  http.get('/api/devices/:id/deployments', ({ request, params }) => {
    const device = devices.find(({ id }) => id === params.id)
    const environment = environments.find(({ id }) => id === device?.environment_id)
    return projectResponse(request, environment?.project_id ?? '', () => {
      if (!device) return undefined
      return { current_deployment_id: currentDeployment(device.id)?.id ?? null, jobs: jobs.filter((job) => job.device_id === device.id) }
    })
  }),
  http.get('/api/cards/:kind-notices', ({ request }) => {
    const kind = new URL(request.url).pathname.endsWith('key-notices') ? 'key' : 'pin'
    return authenticated(request, (user) => HttpResponse.json(
      cards.filter((card) => (user.is_admin || card.owner_id === user.id)
        && (kind === 'key' ? card.key_status : card.pin_status) !== 'VALID'),
      { headers: responseHeaders(request) },
    ))
  }),
  http.post('/api/v2/release-requests', ({ request }) => saveDraft(request, undefined, true)),
  http.put('/api/v2/release-requests/:id', ({ request, params }) => saveDraft(request, String(params.id), true)),
  http.post('/api/v2/rollback-requests', ({ request }) => createRollback(request, true)),
  http.post('/api/v2/deployments/prepare', ({ request }) => prepareDeployment(request, true)),
  http.post('/api/artifacts', ({ request }) => uploadArtifact(request)),
  http.post('/api/release-requests', ({ request }) => saveDraft(request)),
  http.put('/api/release-requests/:id', ({ request, params }) => saveDraft(request, String(params.id))),
  http.post('/api/release-requests/:id/submit', ({ request, params }) => transition(request, String(params.id), 'submit')),
  http.post('/api/release-requests/:id/submission-challenges', ({ request, params }) => prepareDeveloperSubmission(request, String(params.id))),
  http.post('/api/mock-bridge/submission-operations/:id', ({ request, params }) => mockDeveloperSubmission(request, String(params.id))),
  http.post('/api/release-requests/:id/withdraw', ({ request, params }) => transition(request, String(params.id), 'withdraw')),
  http.post('/api/release-requests/:id/resubmit', ({ request, params }) => transition(request, String(params.id), 'resubmit')),
  http.post('/api/rollback-requests', ({ request }) => createRollback(request)),
  http.get('/api/projects/:id/ci', ({ request, params }) => projectResponse(request, String(params.id), () => ciState)),
  http.put('/api/projects/:id/ci', async ({ request }) => {
    const body = await request.json() as { repository: string; artifact_name: string; token?: string }
    if (!ciState.repository && !body.token) return invalidField(request, 'token', 'Cần token GitHub.')
    Object.assign(ciState, { repository: body.repository, artifact_name: body.artifact_name, last_error: null })
    return HttpResponse.json(ciState, { headers: responseHeaders(request) })
  }),
  http.put('/api/projects/:id/ci/me', async ({ request }) => {
    const { github_login } = await request.clone().json() as { github_login: string }
    return authenticated(request, (actor) => {
      ciState.identities = [...ciState.identities.filter((row) => row.user_id !== actor.id),
        { github_login: github_login.toLowerCase(), user_id: actor.id, username: actor.username }]
      return HttpResponse.json(ciState, { headers: responseHeaders(request) })
    })
  }),
  http.post('/api/projects/:id/ci/sync', ({ request }) => {
    ciState.last_sync_at = now()
    return HttpResponse.json(ciState, { headers: responseHeaders(request) })
  }),
  http.get('/api/projects/:id/release-metrics', ({ request, params }) => projectResponse(request, String(params.id), () => releaseMetrics(
    Number(new URL(request.url).searchParams.get('weeks') ?? 12)))),
  http.get('/api/projects/:id/artifacts', ({ request, params }) => {
    const filters = new URL(request.url).searchParams
    const offset = Number(filters.get('offset') ?? 0)
    const limit = Number(filters.get('limit') ?? 50)
    return projectResponse(request, String(params.id), () => mockArtifacts
      .filter(({ artifact }) => artifact.project_id === params.id)
      .map(({ artifact }) => ({ ...artifact, ...archiveState(artifact.id) }))
      .filter((artifact) => filters.get('include_archived') === 'true' || artifact.archived_at === null)
      .sort((a, b) => b.created_at - a.created_at || a.id.localeCompare(b.id))
      .slice(offset, offset + limit))
  }),
  http.post('/api/artifacts/:id/archive', ({ request, params }) => archiveArtifact(request, String(params.id), true)),
  http.post('/api/artifacts/:id/restore', ({ request, params }) => archiveArtifact(request, String(params.id), false)),
  http.get('/api/artifacts', ({ request }) => {
    const projectId = new URL(request.url).searchParams.get('project_id')
    if (!projectId) return authenticated(request, () => failure(request, 422, 'VALIDATION_ERROR', 'Thiếu project_id.'))
    return projectResponse(request, projectId, () => mockArtifacts.map(({ artifact }) => artifact)
      .filter((artifact) => artifact.project_id === projectId))
  }),
  http.get('/api/artifacts/:id', ({ request, params }) => {
    const item = mockArtifacts.find(({ artifact }) => artifact.id === params.id)?.artifact
    return projectResponse(request, item?.project_id ?? '', () => item)
  }),
  http.get('/api/artifacts/:id/download', ({ request, params }) => {
    const item = mockArtifacts.find(({ artifact }) => artifact.id === params.id)
    return authenticated(request, async (user) => {
      if (!canRead(user, item?.artifact.project_id ?? '')) return failure(request, 403, 'FORBIDDEN', 'Không có quyền đọc dự án.')
      if (!item) return failure(request, 404, 'NOT_FOUND', 'Không tìm thấy APK.')
      const bytes = uploadedBytes.get(item.artifact.id) ?? await (await fetch(apkAssets[item.file])).arrayBuffer()
      return new HttpResponse(bytes, { headers: responseHeaders(request, { 'Content-Type': 'application/octet-stream' }) })
    })
  }),
  http.get('/api/projects/:id/members', ({ request, params }) => {
    const id = String(params.id)
    return projectResponse(request, id, () => accounts.filter((user) => user.active).flatMap((user) => {
      const roles = user.memberships.filter((item) => item.project_id === id).map((item) => item.role)
      return roles.length ? [{ id: user.id, username: user.username, display_name: null, roles }] : []
    }))
  }),
  http.get('/api/release-requests/:id/approvals', ({ request, params }) => {
    const item = requests.find(({ id }) => id === params.id)
    return projectResponse(request, item?.project_id ?? '', () =>
      item && approvals.filter((approval) => approval.request_id === item.id).map(approvalView))
  }),
  http.post('/api/release-requests/:id/reject', ({ request, params }) => rejectRequest(request, String(params.id))),
  http.post('/api/release-requests/:id/signing-challenges', ({ request, params }) =>
    signingChallenge(request, String(params.id), false)),
  http.post('/api/v2/release-requests/:id/signing-challenges', ({ request, params }) =>
    signingChallenge(request, String(params.id), true)),
  http.post('/api/approvals/:id/revocation-challenges', ({ request, params }) =>
    revocationChallenge(request, String(params.id))),
  http.post('/api/mock-bridge/approval-operations/:id', ({ request, params }) =>
    bridgeApproval(request, String(params.id))),
  http.post('/api/deployments/prepare', ({ request }) => prepareDeployment(request)),
  http.get('/api/deployments', ({ request }) => authenticated(request, (user) => {
    const filters = new URL(request.url).searchParams
    const project = filters.get('project_id') ?? ''
    if (!canRead(user, project)) return failure(request, 403, 'FORBIDDEN', 'Không có quyền đọc dự án.')
    const mine = filters.get('prepared_by_me') === 'true'
    const status = filters.get('status')
    const offset = Number(filters.get('offset') ?? 0)
    const limit = Number(filters.get('limit') ?? 50)
    return HttpResponse.json(jobs.filter((job) => requestFor(job)?.project_id === project
      && (!mine || job.prepared_by === user.id) && (!status || job.status === status))
      .sort((a, b) => b.prepared_at - a.prepared_at || a.id.localeCompare(b.id))
      .slice(offset, offset + limit).map((job) => ({
        ...job, device_name: devices.find((device) => device.id === job.device_id)?.name,
        prepared_by_username: accounts.find((account) => account.id === job.prepared_by)?.username,
        artifact: mockArtifacts.find(({ artifact }) => artifact.id === requestFor(job)?.artifact_id)?.artifact,
      })), { headers: responseHeaders(request) })
  })),
  http.get('/api/deployments/:id', ({ request, params }) => {
    const item = jobs.find(({ id }) => id === params.id)
    return projectResponse(request, requestFor(item)?.project_id ?? '', () => item)
  }),
  http.post('/api/approvals/:id/emergency-revoke', ({ request, params }) => emergencyRevoke(request, String(params.id))),
  http.post('/api/deployments/:id/mark-unknown', ({ request, params }) => markUnknown(request, String(params.id))),
  ...(import.meta.env.DEV ? [http.post('/api/mock/handoff/:kind/:id', ({ request, params }) =>
    simulateHandoff(request, String(params.kind), String(params.id)))] : []),
  http.get('/api/projects/:id/history', ({ request, params }) => {
    const id = String(params.id)
    return projectResponse(request, id, () => projectHistory(id))
  }),
  http.get('/api/projects/:id/history.csv', ({ request, params }) => {
    const id = String(params.id)
    return authenticated(request, (user) => {
      if (!canRead(user, id)) return failure(request, 403, 'FORBIDDEN', 'Không có quyền xuất lịch sử.')
      if (!projects.some((project) => project.id === id)) return failure(request, 404, 'NOT_FOUND', 'Không tìm thấy dự án.')
      const rows = projectHistory(id).deployments.map((job) =>
        [job.id, job.request_id, job.status, job.installed_sha256 ?? '', job.observed_version_code ?? ''].join(','))
      const header = 'deployment_id,request_id,status,installed_sha256,observed_version_code'
      return new HttpResponse([header, ...rows].join('\r\n') + '\r\n', {
        headers: responseHeaders(request, { 'Content-Type': 'text/csv; charset=utf-8' }),
      })
    })
  }),
  http.get('/api/cards', ({ request }) => authenticated(request, (user) => {
    if (!user.is_admin) return failure(request, 403, 'FORBIDDEN', 'Chỉ Admin xem danh sách quản trị thẻ.')
    const params = new URL(request.url).searchParams
    const status = params.get('status')
    const ownerQuery = params.get('owner_query')?.toLowerCase() ?? ''
    const items = cards.filter((card) => (user.is_admin || card.owner_id === user.id) && (!status || card.status === status)).map((card) => {
      const name = accounts.find((account) => account.id === card.owner_id)?.username ?? card.owner_id
      return { ...card, owner_username: name, owner_display_name: mockCardDisplayName(card) }
    }).filter((card) => [card.owner_username, card.owner_display_name].some((name) => name.toLowerCase().includes(ownerQuery)))
    return HttpResponse.json(items, { headers: responseHeaders(request) })
  })),
  http.get('/api/me/cards', ({ request }) => authenticated(request, (user) =>
    HttpResponse.json(cards.filter((card) => card.owner_id === user.id), { headers: responseHeaders(request) }))),
  cardDetailHandler,
  http.get('/api/me/receipt-archives', ({ request }) => authenticated(request, (user) => {
    const query = new URL(request.url).searchParams
    const offset = Number(query.get('offset') ?? 0)
    const limit = Number(query.get('limit') ?? 10)
    if (!Number.isSafeInteger(offset) || offset < 0 || !Number.isInteger(limit) || limit < 1 || limit > 100) {
      return failure(request, 422, 'VALIDATION_ERROR', 'Tham số phân trang không hợp lệ.')
    }
    const items = receipts.filter((receipt) => cards.some((card) => card.id === receipt.card_id && card.owner_id === user.id))
    return HttpResponse.json({ items: items.slice(offset, offset + limit), offset, limit, total: items.length },
      { headers: responseHeaders(request) })
  })),
]

function projectHistory(projectId: string) {
  const scopedRequests = requests.filter((item) => item.project_id === projectId)
  const scopedApprovals = approvals.filter((approval) => scopedRequests.some((item) => item.id === approval.request_id)).map(approvalView)
  return {
    requests: scopedRequests,
    approvals: scopedApprovals,
    deployments: jobs.filter((job) => scopedRequests.some((item) => item.id === job.request_id)),
    revocations: revocations.filter((item) => scopedApprovals.some((approval) => approval.id === item.approval_id)),
  }
}

const uploadedBytes = new Map<string, ArrayBuffer>()

const draftSchema = z.object({
  project_id: z.uuid(), artifact_id: z.uuid(), environment_id: z.uuid(), device_id: z.uuid(),
  approver_id: z.uuid(), reason: z.string().trim().min(1, 'Nhập lý do.'),
})
const draftV2 = draftSchema.omit({ approver_id: true }).extend({ approver_ids: z.array(z.uuid()).min(1).max(2) })
const rollbackV2 = draftV2.pick({ approver_ids: true, reason: true }).extend({ target_deployment_id: z.uuid() })
const revisionSchema = z.object({ revision: z.number().int().positive() })
const developerSubmissions = new Map<string, {
  id: string; requestId: string; revision: number; action: 'submit' | 'resubmit'; session: string;
  cardId: string; snapshot: string; expires: number; connected: boolean; signed: boolean; completed: boolean;
}>()
function submissionSnapshot(item: ReleaseRequest) {
  return JSON.stringify([item.id, item.revision, item.reason, item.artifact_id, item.environment_id,
    item.device_id, item.approver_id, item.approver_ids, item.target_deployment_id, currentDeployment(item.device_id)?.id])
}
function prepareDeveloperSubmission(request: Request, id: string) {
  return authenticated(request, (user) => mutation(request, user, `/release-requests/${id}/submission-challenges`, (bytes) => {
    const item = requests.find((row) => row.id === id)
    if (!item || item.requester_id !== user.id || !hasProjectRole(user, item.project_id, 'DEVELOPER')) return failure(request, 403, 'FORBIDDEN', 'Cần đúng Developer tạo yêu cầu.')
    const input = revisionSchema.extend({ action: z.enum(['submit', 'resubmit']) }).strict().safeParse(readableJson(bytes))
    if (!input.success) return invalidFields(request, input.error)
    if (input.data.revision !== item.revision) return revisionConflict(request)
    const frozen = freezeError(request, item.project_id)
    if (frozen) return frozen
    const card = cards.find((row) => row.owner_id === user.id && activeCard(row))
    if (!card) return failure(request, 409, 'DEVELOPER_CARD_REQUIRED', 'Cần thẻ Developer còn hiệu lực.')
    const artifact = mockArtifacts.find((row) => row.artifact.id === item.artifact_id)?.artifact
    const op = { id: crypto.randomUUID(), requestId: id, revision: item.revision, action: input.data.action,
      session: token(request), cardId: card.id, snapshot: submissionSnapshot(item), expires: now() + 300,
      connected: false, signed: false, completed: false }
    developerSubmissions.set(op.id, op)
    return HttpResponse.json({ id: op.id, request_id: id, revision: item.revision, action: op.action,
      card_id: card.id, expires_at: op.expires, descriptor: { package_name: artifact?.package_name,
        version_name: artifact?.version_name, reason: item.reason } }, { headers: responseHeaders(request) })
  }))
}
async function mockDeveloperSubmission(request: Request, id: string) {
  const op = developerSubmissions.get(id)
  const session = op && sessions.get(op.session)
  if (!op || !session?.user.active || session.expires <= now()) return failure(request, 403, 'CHALLENGE_SESSION_MISMATCH', 'Phiên xác nhận đã hết hạn.')
  const input = z.object({ flow: z.literal('submit-release'), action: z.string() }).safeParse(await request.json())
  if (!input.success) return invalidFields(request, input.error)
  const reply = (status: string, extra = {}) => HttpResponse.json({ status, ...extra }, { headers: responseHeaders(request) })
  const item = requests.find((row) => row.id === op.requestId)
  const card = cards.find((row) => row.id === op.cardId)
  if (!item || submissionSnapshot(item) !== op.snapshot || op.expires <= now() || op.completed || !activeCard(card)) return reply('failed', { error_code: 'VERSION_CONFLICT' })
  if (input.data.action === 'wrong-owner') return reply('failed', { error_code: 'CARD_OWNER_MISMATCH' })
  if (input.data.action === 'connect') { op.connected = true; return reply('card_connected', { card_id: op.cardId, owner_user_id: session.user.id, card_state: 'issued' }) }
  if (input.data.action !== 'completed') return reply(input.data.action)
  if (!op.connected) return reply('failed', { error_code: 'CARD_OWNER_MISMATCH' })
  op.signed = true
  const response = await transition(new Request(new URL(`/api/release-requests/${item.id}/${op.action}`, request.url), {
    method: 'POST', headers: { Authorization: 'Bearer ' + op.session, 'Idempotency-Key': 'mock-developer-' + id },
    body: JSON.stringify({ revision: op.revision, confirmation_id: id, signature_hex: '3006020101020101' }),
  }), item.id, op.action)
  return response.ok ? reply('completed') : response
}
const rollbackSchema = draftSchema.pick({ approver_id: true, reason: true }).extend({ target_deployment_id: z.uuid() })

function approverError(request: Request, user: Me, projectId: string, approverId: string) {
  if (user.id === approverId) return failure(request, 403, 'SELF_APPROVAL_FORBIDDEN', 'Không thể tự duyệt.')
  const approver = accounts.find((account) => account.id === approverId)
  return !approver || !hasProjectRole(approver, projectId, 'APPROVER')
    ? failure(request, 403, 'APPROVER_MISMATCH', 'Người được chỉ định không có quyền duyệt.') : null
}

function invalidDraft(request: Request, user: Me, data: z.infer<typeof draftSchema>) {
  const { project_id, artifact_id, environment_id, device_id, approver_id } = data
  if (!mockArtifacts.some(({ artifact }) => artifact.id === artifact_id && artifact.project_id === project_id)) {
    return invalidField(request, 'artifact_id', 'APK không thuộc dự án.')
  }
  if (archiveState(artifact_id).archived_at !== null) return failure(request, 409, 'ARTIFACT_ARCHIVED', 'APK đã lưu trữ.')
  if (!environments.some((item) => item.id === environment_id && item.project_id === project_id)) {
    return invalidField(request, 'environment_id', 'Môi trường không thuộc dự án.')
  }
  if (!devices.some((item) => item.id === device_id && item.environment_id === environment_id)) {
    return invalidField(request, 'device_id', 'Thiết bị không thuộc môi trường đã chọn.')
  }
  return approverError(request, user, project_id, approver_id)
}

function developerError(request: Request, user: Me, projectId: string) {
  return hasProjectRole(user, projectId, 'DEVELOPER') ? null
    : failure(request, 403, 'FORBIDDEN', 'Cần vai trò Developer của dự án.')
}

function newRequest(data: z.infer<typeof draftSchema> & { approver_ids?: string[] }, user: Me, rollback?: { target: string; base: string }): ReleaseRequest {
  const timestamp = now()
  return {
    ...data, id: crypto.randomUUID(), release_id: crypto.randomUUID(), requester_id: user.id,
    status: 'DRAFT', revision: 1, approval_round_invalidated: false, action: rollback ? 'ROLLBACK' : 'RELEASE',
    target_deployment_id: rollback?.target ?? null, base_deployment_id: rollback?.base ?? null,
    created_at: timestamp, updated_at: timestamp,
  }
}

function respondRequest(request: Request, item: ReleaseRequest, status = 200) {
  return HttpResponse.json(item, { status, headers: responseHeaders(request) })
}

function saveDraft(request: Request, id?: string, v2 = false) {
  return authenticated(request, (user) => mutation(request, user, (v2 ? '/v2' : '') + (id ? '/release-requests/:id' : '/release-requests'), (bytes) => {
    const body = readableJson(bytes)
    const result = (v2 ? draftV2 : draftSchema).safeParse(body)
    if (!result.success) return invalidFields(request, result.error)
    const ids = 'approver_ids' in result.data ? result.data.approver_ids : [result.data.approver_id]
    const data = { ...result.data, approver_id: ids[0], approver_ids: v2 ? ids : undefined }
    const index = id ? requests.findIndex((item) => item.id === id) : -1
    const existing = requests[index]
    if (id) {
      if (!existing || existing.requester_id !== user.id || existing.project_id !== data.project_id) {
        return failure(request, 403, 'FORBIDDEN', 'Không có quyền sửa yêu cầu.')
      }
      const denied = developerError(request, user, existing.project_id)
      if (denied) return denied
      const revision = revisionSchema.safeParse(body)
      if (!revision.success) return invalidFields(request, revision.error)
      if (revision.data.revision !== existing.revision) return revisionConflict(request)
      if (!canEditDraft(user, existing)) return failure(request, 409, 'INVALID_STATE', 'Chỉ được sửa bản nháp.')
      if (existing.action === 'ROLLBACK' && (['artifact_id', 'environment_id', 'device_id'] as const).some((field) => {
        return data[field] !== existing[field]
      })) return failure(request, 409, 'INVALID_STATE', 'Đích rollback gắn với lượt triển khai đã chọn.')
    } else {
      const denied = developerError(request, user, data.project_id)
      if (denied) return denied
    }
    const quorum = checkApprovers(request, user, data.project_id, data.environment_id, ids)
    if (quorum) return quorum
    const invalid = invalidDraft(request, user, data)
    if (invalid) return invalid
    if (!existing) {
      const created = newRequest(data, user)
      requests.push(created)
      return respondRequest(request, created, 201)
    }
    const saved = { ...existing, ...data, revision: existing.revision + 1, updated_at: now() }
    requests[index] = saved
    return respondRequest(request, saved)
  }))
}

function checkApprovers(request: Request, user: Me, project: string, environment: string, ids: string[]) {
  if (ids.length !== requiredFor(project, environment) || new Set(ids).size !== ids.length) {
    return failure(request, 409, 'QUORUM_NOT_MET', 'Chọn đủ số người duyệt khác nhau.')
  }
  for (const id of ids) {
    const invalid = approverError(request, user, project, id)
    if (invalid) return invalid
  }
  return null
}

function revisionConflict(request: Request) {
  return failure(request, 409, 'VERSION_CONFLICT', 'Revision hiện tại đã thay đổi.')
}

function transition(request: Request, id: string, action: 'submit' | 'withdraw' | 'resubmit') {
  return authenticated(request, (user) => mutation(request, user, '/release-requests/:id/' + action, (bytes) => {
    const index = requests.findIndex((item) => item.id === id)
    const item = requests[index]
    if (!item || item.requester_id !== user.id) return failure(request, 403, 'FORBIDDEN', 'Không có quyền sửa yêu cầu.')
    const denied = developerError(request, user, item.project_id)
    if (denied) return denied
    const revision = (action === 'withdraw' ? revisionSchema : revisionSchema.extend({
      confirmation_id: z.uuid(), signature_hex: z.string().regex(/^(?:[a-fA-F0-9]{2}){8,80}$/),
    })).safeParse(readableJson(bytes))
    if (!revision.success) return invalidFields(request, revision.error)
    if (revision.data.revision !== item.revision) return revisionConflict(request)
    const effective = item.approver_ids ? groupFor(item)?.effective === true : approvals.some((approval) => approval.request_id === id && approval.revision === item.revision
      && approvalView(approval).effective)
    if (action !== 'withdraw') {
      const frozen = freezeError(request, item.project_id)
      if (frozen) return frozen
    }
    const resubmittable = { ...item, approval_round_invalidated: item.approval_round_invalidated || groupFor(item)?.status === 'INVALIDATED' }
    const allowed = action === 'submit' ? canSubmit(user, item)
      : action === 'withdraw' ? canWithdraw(user, item) : canResubmit(user, resubmittable, effective)
    if (!allowed) return failure(request, 409, 'INVALID_STATE', 'Trạng thái yêu cầu không cho phép thao tác.')
    const proof = readableJson(bytes) as { confirmation_id?: string; signature_hex?: string }
    const confirmation = developerSubmissions.get(proof.confirmation_id ?? '')
    if (action !== 'withdraw' && (!confirmation || !confirmation.signed || confirmation.completed
      || confirmation.session !== token(request) || confirmation.requestId !== id || confirmation.action !== action
      || confirmation.snapshot !== submissionSnapshot(item) || confirmation.expires <= now()
      || proof.signature_hex !== '3006020101020101')) return failure(request, 409, 'INVALID_STATE', 'Cần ký xác nhận bằng thẻ Developer.')
    if (action !== 'withdraw') {
      const invalid = checkApprovers(request, user, item.project_id, item.environment_id, approverIds(item))
      if (invalid) return invalid
      if (item.action === 'ROLLBACK' && item.base_deployment_id !== currentDeployment(item.device_id)?.id) {
        return failure(request, 409, 'INVALID_STATE', 'Bản cài hiện hành đã thay đổi.')
      }
    }
    const updated: ReleaseRequest = {
      ...item, status: action === 'withdraw' ? 'WITHDRAWN' : 'PENDING_APPROVAL',
      revision: item.revision + Number(action === 'resubmit'), updated_at: now(), approval_round_invalidated: false, signed_approver_ids: [],
    }
    if (action !== 'withdraw' && confirmation) {
      confirmation.completed = true
      const card = cards.find((row) => row.id === confirmation.cardId)!
      updated.developer_confirmation = { operation_id: confirmation.id, developer_id: user.id, card_id: card.id,
        key_version: card.key_version, descriptor_hash: 'd'.repeat(64), confirmed_at: now() }
    }
    if (action === 'resubmit') for (const approval of approvals) {
      if (approval.request_id === id && approval.status === 'ISSUED') {
        approval.status = 'INVALIDATED'
        approval.effective = false
      }
    }
    if (action !== 'withdraw') beginRound(updated)
    updated.approval_group_id = groupFor(updated)?.id ?? null
    requests[index] = updated
    return respondRequest(request, updated)
  }))
}

function createRollback(request: Request, v2 = false) {
  return authenticated(request, (user) => mutation(request, user, v2 ? '/v2/rollback-requests' : '/rollback-requests', (bytes) => {
    const result = (v2 ? rollbackV2 : rollbackSchema).safeParse(readableJson(bytes))
    if (!result.success) return invalidFields(request, result.error)
    const { target_deployment_id, reason } = result.data
    const ids = 'approver_ids' in result.data ? result.data.approver_ids : [result.data.approver_id]
    const target = jobs.find((item) => item.id === target_deployment_id)
    const source = requests.find((item) => item.id === target?.request_id)
    if (!source || !target) return failure(request, 403, 'FORBIDDEN', 'Không có quyền đọc lượt triển khai.')
    const denied = developerError(request, user, source.project_id)
    if (denied) return denied
    const current = currentDeployment(target.device_id)
    if (!current || target.status !== 'SUCCEEDED'
      || target.id === current.id || (target.finished_at ?? 0) >= (current.finished_at ?? 0)) {
      return failure(request, 409, 'INVALID_STATE', 'Chỉ chọn lượt triển khai thành công trước bản hiện hành.')
    }
    const invalid = checkApprovers(request, user, source.project_id, source.environment_id, ids)
    if (invalid) return invalid
    const item = newRequest({
      project_id: source.project_id, artifact_id: source.artifact_id, environment_id: source.environment_id,
      device_id: source.device_id, approver_id: ids[0], approver_ids: v2 ? ids : undefined, reason,
    }, user, { target: target.id, base: current.id })
    requests.push(item)
    return respondRequest(request, item, 201)
  }))
}

function archiveArtifact(request: Request, id: string, archive: boolean) {
  return authenticated(request, (user) => {
    const artifact = mockArtifacts.find(({ artifact }) => artifact.id === id)?.artifact
    if (!artifact || !canArchiveArtifact(user, artifact)) return failure(request, 403, 'FORBIDDEN', 'Không có quyền lưu trữ APK.')
    return mutation(request, user, '/artifacts/' + id + (archive ? '/archive' : '/restore'), (bytes) => {
      const input = z.object({ reason: z.string().trim().min(1).max(4096), expected_version: z.number().int().positive().nullish() }).strict()
        .safeParse(readableJson(bytes))
      if (!input.success) return invalidFields(request, input.error)
      const state = archiveState(id)
      if (input.data.expected_version != null && input.data.expected_version !== state.version) return revisionConflict(request)
      if (archive === (state.archived_at !== null)) return failure(request, 409, 'INVALID_STATE', 'Trạng thái lưu trữ đã thay đổi.')
      if (archive && requests.some((item) => item.artifact_id === id
        && ['DRAFT', 'PENDING_APPROVAL', 'PARTIALLY_APPROVED', 'APPROVED'].includes(item.status)
        && !approvals.some((approval) => approval.request_id === item.id && approval.revision === item.revision && approval.status === 'CONSUMED'))) {
        return failure(request, 409, 'ARTIFACT_IN_USE', 'APK có yêu cầu chưa kết thúc.')
      }
      const updated = { archived_at: archive ? now() : null, archived_by: archive ? user.id : null,
        archive_reason: archive ? input.data.reason : null, version: state.version + 1 }
      archiveStates.set(id, updated)
      return HttpResponse.json({ ...artifact, ...updated }, { headers: responseHeaders(request) })
    })
  })
}

function uploadArtifact(request: Request) {
  return authenticated(request, (user) => {
    const projectId = new URL(request.url).searchParams.get('project_id')
    if (!projectId) return invalidField(request, 'project_id', 'Thiếu dự án.')
    const denied = developerError(request, user, projectId)
    if (denied) return denied
    if (Number(request.headers.get('Content-Length')) > maxApkBytes) {
      return failure(request, 413, 'APK_TOO_LARGE', 'APK vượt giới hạn 100 MiB.')
    }
    return mutation(request, user, '/artifacts', async (bytes) => {
      if (bytes.byteLength > maxApkBytes) return failure(request, 413, 'APK_TOO_LARGE', 'APK vượt giới hạn 100 MiB.')
      if (request.headers.get('Content-Type') !== 'application/octet-stream') {
        return invalidField(request, 'file', 'APK phải gửi dạng application/octet-stream.')
      }
      const sha256 = await digest(bytes)
      const fixture = mockArtifacts.find(({ artifact }) => artifact.sha256 === sha256)
      const policy = apkPolicies.get(projectId)
      if (!fixture || !policy || fixture.artifact.package_name !== policy.package_name
        || fixture.artifact.certificate_sha256 !== policy.certificate_sha256) {
        return failure(request, 409, 'APK_POLICY_MISMATCH', 'Package hoặc chứng chỉ không khớp chính sách mock.')
      }
      const existing = mockArtifacts.find(({ artifact }) => artifact.sha256 === sha256 && artifact.project_id === projectId)
      if (existing) return HttpResponse.json(existing.artifact, { headers: responseHeaders(request) })
      const artifact = { ...fixture.artifact, id: crypto.randomUUID(), project_id: projectId, uploaded_by: user.id, created_at: now() }
      mockArtifacts.push({ artifact, file: fixture.file })
      uploadedBytes.set(artifact.id, bytes)
      return HttpResponse.json(artifact, { status: 201, headers: responseHeaders(request) })
    })
  })
}

const reasonInput = z.object({ reason: z.string().trim().min(1, 'Nhập lý do.') })
const prepareInput = z.object({ approval_id: z.uuid(), runner_id: z.uuid() })

function releaseView(item: ReleaseRequest): ReleaseRequest {
  const group = groupFor(item)
  return { ...item, approval_group: group,
    signed_approver_ids: approvals.filter((approval) => approval.request_id === item.id && approval.revision === item.revision)
      .map((approval) => approval.approver_id) }
}

function requestFor(job: Job | undefined) {
  return requests.find((item) => item.id === job?.request_id)
}

function approvalView(approval: ApprovalRecord): ApprovalRecord {
  const item = requests.find((request) => request.id === approval.request_id)
  if (approval.status === 'ISSUED' && (approval.expires_at <= now() || item?.revision !== approval.revision)) {
    return { ...approval, status: approval.expires_at <= now() ? 'EXPIRED' : 'INVALIDATED',
      effective: false, effective_reasons: [approval.expires_at <= now() ? 'EXPIRED' : 'INVALIDATED'] }
  }
  if (approval.status === 'ISSUED') {
    const card = cards.find((entry) => entry.id === approval.card_id)
    const approver = accounts.find((entry) => entry.id === approval.approver_id)
    if (!card || card.status !== 'ACTIVE' || card.key_expires_at <= now() || card.pin_expires_at <= now()
      || !approver || !item || !hasProjectRole(approver, item.project_id, 'APPROVER')) {
      return { ...approval, effective: false, effective_reasons: ['INVALID_STATE'] }
    }
  }
  return approval
}

function replaceJob(job: Job) {
  const index = jobs.findIndex((item) => item.id === job.id)
  jobs[index] = job
}

function rejectRequest(request: Request, id: string) {
  return authenticated(request, (user) => mutation(request, user, '/release-requests/:id/reject', (bytes) => {
    const result = revisionSchema.extend(reasonInput.shape).safeParse(readableJson(bytes))
    if (!result.success) return invalidFields(request, result.error)
    const index = requests.findIndex((item) => item.id === id)
    const item = requests[index]
    if (!item || !canRead(user, item.project_id)) return failure(request, 403, 'FORBIDDEN', 'Không có quyền đọc yêu cầu.')
    if (item.requester_id === user.id) return failure(request, 403, 'SELF_APPROVAL_FORBIDDEN', 'Không thể tự duyệt.')
    if (!isAssignedApprover(user, item) || !hasProjectRole(user, item.project_id, 'APPROVER')) {
      return failure(request, 403, 'APPROVER_MISMATCH', 'Chỉ người duyệt được chỉ định mới có thể từ chối.')
    }
    if (item.revision !== result.data.revision) return revisionConflict(request)
    if (!canReject(user, item)) return failure(request, 409, 'INVALID_STATE', 'Yêu cầu không còn chờ duyệt.')
    const updated: ReleaseRequest = { ...item, status: 'REJECTED', updated_at: now() }
    requests[index] = updated
    return respondRequest(request, updated)
  }))
}

function approvalBlock(request: Request, approval: ApprovalRecord) {
  if (approval.status === 'CONSUMED') return failure(request, 409, 'APPROVAL_CONSUMED', 'Lượt duyệt đã được sử dụng.')
  if (approval.status === 'REVOKED') return failure(request, 409, 'APPROVAL_REVOKED', 'Lượt duyệt đã bị hủy.')
  if (approval.status !== 'ISSUED' || !approval.effective) {
    return failure(request, 409, 'INVALID_STATE', 'Lượt duyệt không còn hiệu lực.')
  }
  return null
}

function prepareDeployment(request: Request, v2 = false) {
  return authenticated(request, (user) => mutation(request, user, v2 ? '/v2/deployments/prepare' : '/deployments/prepare', (bytes) => {
    const groupInput = prepareInput.omit({ approval_id: true }).extend({ approval_group_id: z.uuid() })
    const result = (v2 ? groupInput : prepareInput).safeParse(readableJson(bytes))
    if (!result.success) return invalidFields(request, result.error)
    const data = result.data
    const groupId = 'approval_group_id' in data ? data.approval_group_id : null
    const approval = 'approval_id' in data ? approvals.find((item) => item.id === data.approval_id) : undefined
    const item = requests.find((entry) => groupId ? groupFor(entry)?.id === groupId : entry.id === approval?.request_id)
    if (!item) return failure(request, groupId ? 409 : 403, groupId ? 'APPROVAL_GROUP_INVALID' : 'FORBIDDEN', 'Lượt duyệt không hợp lệ.')
    if (!hasProjectCapability(user, item.project_id, 'deployment.prepare')) return failure(request, 403, 'FORBIDDEN', 'Cần quyền chuẩn bị triển khai.')
    if (item.requester_id === user.id) return failure(request, 403, 'SELF_DEPLOY_FORBIDDEN', 'Không thể triển khai yêu cầu do mình tạo.')
    const frozen = freezeError(request, item.project_id)
    if (frozen) return frozen
    const group = groupFor(item)
    if (groupId) {
      if (group && group.status !== 'INVALIDATED' && group.signed_count < group.required_count) {
        return failure(request, 409, 'QUORUM_NOT_MET', 'Chưa đủ số người duyệt.')
      }
      if (!group?.effective) return failure(request, 409, 'APPROVAL_GROUP_INVALID', 'Nhóm duyệt không hiệu lực.')
    } else if (approval) {
      if (item.approver_ids) return failure(request, 409, 'APPROVAL_GROUP_INVALID', 'Cần chuẩn bị theo nhóm duyệt.')
      const blocked = approvalBlock(request, approvalView(approval))
      if (blocked) return blocked
    }
    if (item.status !== 'APPROVED') return failure(request, 409, 'INVALID_STATE', 'Yêu cầu chưa được duyệt.')
    const device = devices.find((entry) => entry.id === item.device_id)
    if (device?.runner_id !== data.runner_id) return invalidField(request, 'runner_id', 'Runner chưa được gán cho thiết bị.')
    if (jobs.some((job) => job.device_id === item.device_id && ['STARTED', 'UNKNOWN'].includes(job.status))) {
      return failure(request, 409, 'DEVICE_BUSY', 'Thiết bị đang bị khóa.')
    }
    if (jobs.some((job) => job.status === 'PREPARED' && (groupId ? job.approval_group_id === groupId : job.approval_id === approval?.id))) {
      return failure(request, 409, 'DEVICE_BUSY', 'Lượt duyệt đã có triển khai đang chuẩn bị.')
    }
    const job: Job = {
      id: crypto.randomUUID(), request_id: item.id, approval_id: approval?.id ?? null, approval_group_id: groupId,
      device_id: item.device_id, runner_id: data.runner_id, prepared_by: user.id, status: 'PREPARED', prepared_at: now(),
      started_at: null, finished_at: null, observed_version_code: null, installed_sha256: null, reason: null,
    }
    jobs.push(job)
    return HttpResponse.json(job, { status: 201, headers: responseHeaders(request) })
  }))
}

function revokeApproval(approval: ApprovalRecord, actor: Me, reason: string) {
  const index = approvals.findIndex((item) => item.id === approval.id)
  const updated: ApprovalRecord = { ...approval, status: 'REVOKED', effective: false,
    effective_reasons: ['APPROVAL_REVOKED'], revoked_by: actor.id, revoked_reason: reason }
  approvals[index] = updated
  revocations.push({ id: crypto.randomUUID(), approval_id: approval.id, actor_id: actor.id, reason, created_at: now() })
  for (const job of jobs.filter((item) => (item.approval_id === approval.id || (item.approval_group_id && item.request_id === approval.request_id)) && item.status === 'PREPARED')) {
    replaceJob({ ...job, status: 'CANCELLED', finished_at: now(), reason })
  }
  return updated
}

function emergencyRevoke(request: Request, id: string) {
  return authenticated(request, async (user) => {
    if (!user.is_admin) return failure(request, 403, 'FORBIDDEN', 'Cần quyền quản trị.')
    const result = reasonInput.safeParse(await request.json().catch(() => null))
    if (!result.success) return invalidFields(request, result.error)
    const approval = approvals.find((item) => item.id === id)
    if (!approval) return failure(request, 404, 'NOT_FOUND', 'Không tìm thấy lượt duyệt.')
    if (!canEmergencyRevoke(user, approvalView(approval))) {
      return approvalBlock(request, approvalView(approval)) ?? failure(request, 409, 'INVALID_STATE', 'Không thể hủy lượt duyệt.')
    }
    return HttpResponse.json(revokeApproval(approval, user, result.data.reason), { headers: responseHeaders(request) })
  })
}

function markUnknown(request: Request, id: string) {
  return authenticated(request, async (user) => {
    if (!user.is_admin) return failure(request, 403, 'FORBIDDEN', 'Cần quyền quản trị.')
    const result = reasonInput.safeParse(await request.json().catch(() => null))
    if (!result.success) return invalidFields(request, result.error)
    const job = jobs.find((item) => item.id === id)
    if (!job) return failure(request, 404, 'NOT_FOUND', 'Không tìm thấy lượt triển khai.')
    if (!canMarkUnknown(user, job)) return failure(request, 409, 'INVALID_STATE', 'Không thể đánh dấu lượt triển khai này.')
    const updated: Job = { ...job, status: 'UNKNOWN', reason: result.data.reason }
    replaceJob(updated)
    return HttpResponse.json(updated, { headers: responseHeaders(request) })
  })
}

function queued(request: Request) {
  return new HttpResponse(null, { status: 202, headers: responseHeaders(request) })
}

function simulateHandoff(request: Request, kind: string, id: string) {
  return authenticated(request, (user) => {
    if (kind === 'run') return simulateRun(request, user, id)
    return failure(request, 404, 'NOT_FOUND', 'Không tìm thấy thao tác mô phỏng.')
  })
}

type ApprovalOperation = {
  view: SigningChallenge
  session: string
  connected: boolean
  revocation?: { id: string; reason: string }
}
const approvalOperations = new Map<string, ApprovalOperation>()
const challengeInput = revisionSchema.extend({
  card_id: cardIdInput, comparison_version: z.string(), comparison_ack: z.boolean(),
})

function approverAccess(request: Request, user: Me, item: ReleaseRequest | undefined) {
  if (item?.requester_id === user.id) return failure(request, 403, 'SELF_APPROVAL_FORBIDDEN', 'Không thể tự duyệt.')
  if (!item || !canOpenSigning(user, item)) return failure(request, 403, 'APPROVER_MISMATCH', 'Cần đúng người được chỉ định.')
}

function signingBlock(request: Request, item: ReleaseRequest, user: Me, cardId: string) {
  const frozen = freezeError(request, item.project_id)
  if (frozen) return frozen
  if (item.approval_round_invalidated || groupFor(item)?.status === 'INVALIDATED') {
    return failure(request, 409, 'APPROVAL_GROUP_INVALID', 'Vòng duyệt đã mất hiệu lực.')
  }
  if (!canSign(user, item) || approvals.some((approval) => approval.request_id === item.id && approval.revision === item.revision
    && (approval.approver_id === user.id || approval.card_id === cardId))) {
    return failure(request, 409, 'INVALID_STATE', 'Không thể ký thêm trong vòng duyệt này.')
  }
}

const activeCard = (card: Card | undefined): card is Card => !!card && card.status === 'ACTIVE'
  && card.key_expires_at > now() && card.pin_expires_at > now()
const invalidCard = (request: Request) => failure(request, 409, 'INVALID_STATE', 'Thẻ mô phỏng không còn hợp lệ.')
const staleComparison = (request: Request) => failure(request, 409, 'COMPARISON_STALE', 'Kết quả so sánh không còn hiện hành.')

async function storeApprovalOperation(request: Request, item: ReleaseRequest, user: Me, card: Card,
  comparison: Awaited<ReturnType<typeof comparisonFor>>, revocation?: ApprovalOperation['revocation']) {
  const id = crypto.randomUUID()
  const expires_at = now() + 300
  const action = revocation ? 'REVOKE_APPROVAL' : item.action
  const descriptor: SigningChallenge['descriptor'] = {
    ...descriptorFor(item, comparison?.proposed.sha256 ?? '', comparison, {
      approver_user_id: user.id, card_id: card.id, key_version: card.key_version, expires_at,
    }),
    challenge_id: id, action,
  }
  const descriptor_hash = await digest(new TextEncoder().encode(JSON.stringify(descriptor)).buffer as ArrayBuffer)
  const view: SigningChallenge = { id, request_id: item.id, revision: item.revision, card_id: card.id, key_version: card.key_version,
    action, descriptor, descriptor_hash, expires_at, completed_at: null }
  approvalOperations.set(id, { view, session: token(request), revocation, connected: false })
  return HttpResponse.json(view, { headers: responseHeaders(request) })
}

function signingChallenge(request: Request, id: string, grouped: boolean) {
  return authenticated(request, (user) => {
    const check = approverAccess(request, user, requests.find((item) => item.id === id))
    if (check) return check
    const route = grouped ? '/v2/release-requests/:id/signing-challenges' : '/release-requests/:id/signing-challenges'
    return mutation(request, user, route, async (bytes) => {
      const input = challengeInput.safeParse(readableJson(bytes))
      if (!input.success) return invalidFields(request, input.error)
      const item = requests.find((entry) => entry.id === id)!
      const card = cards.find((entry) => entry.id === input.data.card_id && entry.owner_id === user.id)
      if (!card) return failure(request, 403, 'FORBIDDEN', 'Cần dùng thẻ của chính mình.')
      if (item.revision !== input.data.revision) return revisionConflict(request)
      const denied = signingBlock(request, item, user, input.data.card_id)
      if (denied) return denied
      if (!!groupFor(item) !== grouped) return failure(request, 409, 'QUORUM_NOT_MET', 'Dùng API đúng với vòng duyệt.')
      if (!activeCard(card)) return invalidCard(request)
      const comparison = await comparisonFor(item)
      if (!input.data.comparison_ack || !comparison || comparison.comparison_version !== input.data.comparison_version) {
        return staleComparison(request)
      }
      if (comparison.policy_warnings.some((warning) => warning !== 'PERMISSIONS_ADDED')) {
        return failure(request, 409, 'APK_POLICY_MISMATCH', 'APK không khớp chính sách dự án.')
      }
      return storeApprovalOperation(request, item, user, card, comparison)
    })
  })
}

function revocationChallenge(request: Request, id: string) {
  return authenticated(request, (user) => {
    const approval = approvals.find((entry) => entry.id === id)
    const item = requests.find((entry) => entry.id === approval?.request_id)
    const denied = approverAccess(request, user, item)
    if (denied) return denied
    return mutation(request, user, '/approvals/:id/revocation-challenges', async (bytes) => {
      const input = reasonInput.extend({ card_id: cardIdInput }).safeParse(readableJson(bytes))
      if (!input.success) return invalidFields(request, input.error)
      const latest = approvals.find((entry) => entry.id === id)
      if (!item || !latest || !canCancelApproval(user, item, approvalView(latest)) || latest.card_id !== input.data.card_id) {
        return failure(request, 409, 'INVALID_STATE', 'Không thể hủy lượt duyệt này.')
      }
      const card = cards.find((entry) => entry.id === input.data.card_id && entry.owner_id === user.id)
      if (!activeCard(card)) return invalidCard(request)
      return storeApprovalOperation(request, item, user, card, await comparisonFor(item), { id, reason: input.data.reason })
    })
  })
}

async function bridgeApproval(request: Request, id: string) {
  const operation = approvalOperations.get(id)
  const session = operation && sessions.get(operation.session)
  if (!operation || !session?.user.active || session.expires <= now()) {
    return failure(request, 403, 'CHALLENGE_SESSION_MISMATCH', 'Phiên tạo thử thách không còn hợp lệ.')
  }
  const input = z.object({ flow: z.enum(['sign', 'revoke-approval']), action: z.string() }).safeParse(await request.json().catch(() => null))
  if (!input.success) return invalidFields(request, input.error)
  const { view, revocation } = operation
  if (input.data.flow !== (revocation ? 'revoke-approval' : 'sign')) return failure(request, 409, 'INVALID_STATE', 'Thao tác không khớp phiên ký.')
  const reply = (status: string, extra?: object) => HttpResponse.json({ status, ...extra }, { headers: responseHeaders(request) })
  if (view.expires_at <= now()) return reply('failed', { error_code: 'CHALLENGE_EXPIRED' })
  if (view.completed_at !== null) return reply('unknown')
  const user = refreshAccess(session.user)
  const item = requests.find((entry) => entry.id === view.request_id)
  const denied = approverAccess(request, user, item)
  if (denied || !item) return denied ?? failure(request, 409, 'INVALID_STATE', 'Yêu cầu không còn tồn tại.')
  if (item.revision !== view.revision) return reply('failed', { error_code: 'VERSION_CONFLICT' })
  const card = cards.find((entry) => entry.id === view.card_id && entry.owner_id === user.id)
  if (!activeCard(card) || card.key_version !== view.key_version) return invalidCard(request)

  switch (input.data.action) {
    case 'wrong-owner': {
      operation.connected = false
      const other = cards.find((entry) => entry.owner_id !== user.id && entry.status === 'ACTIVE')
      return reply('failed', { error_code: 'CARD_OWNER_MISMATCH', owner_user_id: other?.owner_id, card_id: other?.id })
    }
    case 'connect':
      operation.connected = true
      return reply('card_connected', { owner_user_id: user.id, card_id: card.id, card_state: 'issued' })
    case 'cancelled':
    case 'unknown':
    case 'failed':
      operation.connected = false
      return reply(input.data.action)
    case 'completed':
      break
    default:
      return failure(request, 409, 'INVALID_STATE', 'Thao tác mô phỏng không hợp lệ.')
  }
  if (!operation.connected) return reply('failed', { error_code: 'CARD_OWNER_MISMATCH' })
  if (revocation) {
    const approval = approvals.find((entry) => entry.id === revocation.id)
    if (!approval || !canCancelApproval(user, item, approvalView(approval))) {
      return reply('failed', { error_code: 'INVALID_STATE' })
    }
    card.last_sign_counter = (BigInt(card.last_sign_counter) + 1n).toString()
    revokeApproval(approval, user, revocation.reason)
  } else {
    const comparison = await comparisonFor(item)
    const latest = requests.find((entry) => entry.id === item.id)
    if (latest?.revision !== view.revision) return reply('failed', { error_code: 'VERSION_CONFLICT' })
    if (comparison?.comparison_version !== view.descriptor.comparison_version || latest.device_id !== view.descriptor.device_id
      || latest.artifact_id !== view.descriptor.artifact_id) return reply('failed', { error_code: 'COMPARISON_STALE' })
    if (groupFor(latest)?.id !== view.descriptor.approval_group_id || groupFor(latest)?.status === 'INVALIDATED') {
      return reply('failed', { error_code: 'APPROVAL_GROUP_INVALID' })
    }
    if (view.completed_at !== null) return reply('unknown')
    if (view.expires_at <= now()) return reply('failed', { error_code: 'CHALLENGE_EXPIRED' })
    if (!operation.connected) return reply('failed', { error_code: 'CARD_OWNER_MISMATCH' })
    const blocked = signingBlock(request, latest, user, card.id)
    if (blocked) return blocked
    const counter = (BigInt(card.last_sign_counter) + 1n).toString()
    card.last_sign_counter = counter
    const issued = now()
    const approvalId = crypto.randomUUID()
    signedDescriptors.set(approvalId, view.descriptor)
    approvals.push({
      id: approvalId, request_id: latest.id, revision: latest.revision, approver_id: user.id, card_id: card.id,
      key_version: card.key_version, descriptor_hash: view.descriptor_hash, sign_counter: counter, signature_hex: '3006020101020101',
      status: 'ISSUED', issued_at: issued, expires_at: issued + 86400, revoked_reason: null, revoked_by: null,
      effective: true, effective_reasons: [],
    })
    storeMockReceipt({ id: crypto.randomUUID(), card_id: card.id, key_version: card.key_version, sign_counter: counter,
      descriptor_hash: view.descriptor_hash, signature_hex: '3006020101020101' })
    const signed = releaseView(latest).signed_approver_ids ?? []
    requests[requests.indexOf(latest)] = { ...latest, signed_approver_ids: signed,
      base_deployment_id: view.descriptor.base_deployment_id,
      status: signed.length >= approverIds(latest).length ? 'APPROVED' : 'PARTIALLY_APPROVED', updated_at: issued }
  }
  view.completed_at = now()
  return reply('completed')
}

function simulateRun(request: Request, user: Me, id: string) {
  const job = jobs.find((item) => item.id === id)
  const item = requestFor(job)
  if (!job || !item) return failure(request, 403, 'FORBIDDEN', 'Không tìm thấy lượt triển khai trong phạm vi truy cập.')
  if (job.prepared_by !== user.id) return failure(request, 403, 'PREPARER_MISMATCH', 'Cần đúng người đã chuẩn bị.')
  if (!hasProjectCapability(user, item.project_id, 'deployment.run_own')) return failure(request, 403, 'FORBIDDEN', 'Cần quyền chạy triển khai.')
  if (item.requester_id === user.id) return failure(request, 403, 'SELF_DEPLOY_FORBIDDEN', 'Không thể triển khai yêu cầu do mình tạo.')
  const frozen = freezeError(request, item.project_id)
  if (frozen) return frozen
  if (job.status !== 'PREPARED') return failure(request, 409, 'INVALID_STATE', 'Lượt triển khai không còn ở trạng thái đã chuẩn bị.')
  const group = job.approval_group_id ? groupFor(item) : null
  const members = group ? group.members.flatMap(({ approval_id }) => approval_id ? [approval_id] : []) : [job.approval_id]
  if (job.approval_group_id && (!group?.effective || group.id !== job.approval_group_id)) {
    return failure(request, 409, 'APPROVAL_GROUP_INVALID', 'Nhóm duyệt không còn hiệu lực.')
  }
  for (const member of members) {
    const approval = approvals.find((entry) => entry.id === member)
    if (!approval) return failure(request, 409, 'INVALID_STATE', 'Không tìm thấy lượt duyệt.')
    const blocked = approvalBlock(request, approvalView(approval))
    if (blocked) return blocked
  }
  if (jobs.some((entry) => entry.device_id === job.device_id && ['STARTED', 'UNKNOWN'].includes(entry.status))) {
    return failure(request, 409, 'DEVICE_BUSY', 'Thiết bị đang bị khóa.')
  }
  const artifact = mockArtifacts.find((entry) => entry.artifact.id === item.artifact_id)?.artifact
  if (!artifact) return failure(request, 409, 'INVALID_STATE', 'Không tìm thấy APK.')
  for (const approval of approvals.filter((entry) => members.includes(entry.id))) {
    Object.assign(approval, { status: 'CONSUMED', effective: false, effective_reasons: ['APPROVAL_CONSUMED'] })
  }
  replaceJob({ ...job, status: 'STARTED', started_at: now() })
  setTimeout(() => {
    const current = jobs.find((entry) => entry.id === id)
    if (current?.status !== 'STARTED') return
    replaceJob({ ...current, status: 'SUCCEEDED', finished_at: now(),
      installed_sha256: artifact.sha256, observed_version_code: artifact.version_code })
  }, 8500)
  return queued(request)
}

// shortcut: fixed sample series for the mock UI; the real backend derives them from deployments and request events.
function releaseMetrics(weeks: number) {
  const week = 7 * 86400
  const monday = now() - ((now() - (4 * 86400 - 7 * 3600)) % week)
  const rows = Array.from({ length: weeks }, (_, index) => {
    const deployments = [2, 3, 1, 4, 2, 0, 3, 5, 2, 3, 4, 2][index % 12]
    const failed = index % 4 === 1 ? 1 : 0
    return { start: monday - (weeks - 1 - index) * week, deployments, failed,
      failure_rate: deployments + failed ? failed / (deployments + failed) : null,
      approvals: deployments, approval_wait_median: deployments ? (1 + (index % 5)) * 2700 : null,
      recoveries: failed, recovery_median: failed ? (2 + (index % 3)) * 3600 : null }
  })
  const sum = (key: 'deployments' | 'failed' | 'approvals' | 'recoveries') => rows.reduce((total, row) => total + row[key], 0)
  const deployments = sum('deployments'), failed = sum('failed')
  return { weeks: rows, summary: { deployments, per_week: deployments / weeks, failed,
    failure_rate: deployments + failed ? failed / (deployments + failed) : null, approvals: sum('approvals'),
    approval_wait_median: 5400, recoveries: sum('recoveries'), recovery_median: 10800, unrecovered: 0 } }
}

// shortcut: one shared GitHub link for every mock project; the backend keeps one per project.
const ciState: CiView = {
  repository: mockRepository, artifact_name: 'releasepass-apk', connected_at: now() - 86400, last_sync_at: now() - 120,
  last_error: null, identities: [{ github_login: 'tutu99999', user_id: accounts[1].id, username: accounts[1].username }],
  builds: [
    ...mockArtifacts.map(({ artifact }) => ({ ...artifact.ci!, status: 'IMPORTED', reason: null, artifact_id: artifact.id,
      developer_id: accounts[1].id, imported_at: artifact.ci!.built_at + 60 })).reverse(),
    { run_id: 9099, run_number: 39, run_url: `https://github.com/${mockRepository}/actions/runs/9099`, repository: mockRepository,
      status: 'REJECTED', reason: 'APK không khớp chính sách APK (package/chứng chỉ ký).', artifact_id: null,
      developer_id: accounts[1].id, commit_sha: '0ff1ce0'.padEnd(40, '0'), branch: 'debug-build', actor: 'TuTu99999',
      commit_message: 'Thử build debug', built_at: now() - 7200, imported_at: now() - 7100 },
  ],
}
