import { http, HttpResponse } from 'msw'
import { z } from 'zod'
import type { ApkPolicy, AuditEvent, CardKey, Runner, User } from '@/types/admin'
import type { Card, Device, Environment, Me, Project } from '@/types/phase-one'
import { authenticated, digest, failure, invalidField, invalidFields, mutation, now, projectResponse, readableJson, responseHeaders, sessions } from './http'
import { ownerRecoveries } from './recovery-store'
import { accounts, cards, devices, environments, jobs, mockArtifacts, mockPassword, projects, refreshAccess, requests } from './seed'

const text = z.string().trim().min(1, 'Trường này bắt buộc.').max(128, 'Tối đa 128 ký tự.')
const nameInput = z.object({ name: text })
const roleInput = z.enum(['DEVELOPER', 'APPROVER'])
const cardDays = z.number().int().min(1).max(365)
const passwordDigests = new Map<string, { salt: string; hash: string }>()
const runners: Runner[] = devices.flatMap((device, index) => device.runner_id ? [{
  id: device.runner_id, name: `Runner staging ${index + 1}`, active: true, version: 1, created_at: now(), last_seen_at: null,
}] : [])
const apk = mockArtifacts[0].artifact
export const apkPolicies = new Map<string, ApkPolicy>(projects.map((project) => [project.id, {
  package_name: apk.package_name, certificate_sha256: apk.certificate_sha256, version: 1,
}]))
const publicKey = '046b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296'
  + '4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5'
const cardKeys: CardKey[] = cards.map((card) => ({
  card_id: card.id, key_version: card.key_version, public_key_hex: publicKey, fingerprint: card.fingerprint,
  valid_from: card.key_expires_at - card.key_validity_days * 86400, expires_at: card.key_expires_at,
}))
const anchors: number[] = []
const integrity = () => ({ total: audit.length, valid: true, problems: [], head: 'a'.repeat(64), anchors: anchors.length,
  latest_anchor_at: anchors.at(-1) ?? null })
const audit: AuditEvent[] = [{
  id: '1', actor: 'admin', actor_username: 'admin', action: 'mock.seed', entity_type: 'project', entity_id: projects[0].id,
  project_id: projects[0].id, correlation_id: 'mock-seed', created_at: now(), payload: { name: projects[0].name },
}]

function credentialDigest(salt: string, value: string) {
  return digest(new TextEncoder().encode(salt + value).buffer as ArrayBuffer)
}

export async function storePassword(id: string, value: string) {
  const salt = crypto.randomUUID()
  const hash = await credentialDigest(salt, value)
  passwordDigests.set(id, { salt, hash })
}

export async function checkPassword(id: string, value: string, seedPassword: string) {
  const entry = passwordDigests.get(id)
  return entry ? (await credentialDigest(entry.salt, value)) === entry.hash : value === seedPassword
}

export function recordAudit(request: Request, actor: Me, action: string, entity: string, id: string, projectId: string | null, payload: Record<string, unknown>) {
  const headers = responseHeaders(request)
  audit.unshift({
    id: String(audit.length + 1), actor: actor.id, actor_username: actor.username, action, entity_type: entity, entity_id: id, project_id: projectId,
    created_at: now(), correlation_id: headers.get('X-Correlation-ID')!, payload,
  })
  return headers
}

function viewUser({ id, username, active, is_admin, archived_at }: Me): User {
  return { id, username, active, is_admin, archived_at: archived_at ?? null }
}

function admin(request: Request, action: (user: Me) => Response | Promise<Response>) {
  return authenticated(request, (user) => user.is_admin
    ? action(user) : failure(request, 403, 'FORBIDDEN', 'Cần quyền quản trị.'))
}

function missing(request: Request) {
  return failure(request, 404, 'NOT_FOUND', 'Không tìm thấy dữ liệu.')
}

function write<S extends z.ZodType>(request: Request, schema: S, apply: (data: z.output<S>, user: Me) => Response | Promise<Response>, route?: string) {
  return admin(request, async (user) => {
    async function applyBody(body: unknown) {
      const parsed = schema.safeParse(body)
      return parsed.success ? apply(parsed.data, user) : invalidFields(request, parsed.error)
    }
    return route ? mutation(request, user, route, (bytes) => applyBody(readableJson(bytes)))
      : applyBody(await request.json().catch(() => null))
  })
}

function membership(request: Request, actor: Me, projectId: string, userId: string, role: z.infer<typeof roleInput>, remove: boolean) {
  const project = projects.find((item) => item.id === projectId)
  const user = accounts.find((item) => item.id === userId)
  if (!project || !user) return missing(request)
  const current = user.memberships.findIndex((item) => item.project_id === projectId && item.role === role)
  if (remove ? current < 0 : current >= 0) return failure(request, 409, 'INVALID_STATE', 'Vai trò đã thay đổi.')
  if (remove) user.memberships.splice(current, 1)
  else user.memberships.push({ project_id: projectId, project_name: project.name, role })
  refreshAccess(user)
  const headers = recordAudit(request, actor, remove ? 'membership.remove' : 'membership.assign', 'user', userId, projectId, { role })
  if (remove) return new HttpResponse(null, { status: 204, headers })
  return HttpResponse.json({ id: user.id, username: user.username, display_name: null,
    roles: user.memberships.filter((item) => item.project_id === projectId).map((item) => item.role) }, { headers })
}

function cardRead(request: Request, id: string, read: (card: Card) => Card | CardKey[]) {
  return authenticated(request, (actor) => {
    const card = cards.find((item) => item.id === id)
    if (!actor.is_admin && card?.owner_id !== actor.id) return failure(request, 403, 'FORBIDDEN', 'Không có quyền đọc thẻ.')
    if (!card) return missing(request)
    return HttpResponse.json(read(card), { headers: responseHeaders(request) })
  })
}

const policies = ['rotation', 'pin'] as const
export const adminHandlers = [
  http.get('/api/admin/overview', ({ request }) => admin(request, () => {
    const active = cards.filter((card) => card.status === 'ACTIVE')
    const before = now() + 14 * 86400
    const pin = (card: Card) => card.pin_expires_at <= before
    const key = (card: Card) => card.key_expires_at <= before
    const people = accounts.filter((user) => user.active && !user.archived_at && !user.is_admin)
    const listed = (items: typeof accounts) => ({ count: items.length, usernames: items.map((user) => user.username).sort().slice(0, 5) })
    const pending = [...ownerRecoveries.values()].filter((row) => row.status === 'PENDING' && row.expires_at > now())
    const username = (id: string) => accounts.find((user) => user.id === id)?.username ?? id
    const byProject = projects.map((project) => {
      const scoped = jobs.filter((job) => requests.some((item) => item.id === job.request_id && item.project_id === project.id))
      return { project_id: project.id, project_name: project.name,
        unknown: scoped.filter((job) => job.status === 'UNKNOWN').length, started: scoped.filter((job) => job.status === 'STARTED').length }
    }).filter((row) => row.unknown || row.started)
    return HttpResponse.json({
      users: accounts.filter((user) => !user.archived_at).length, active_users: accounts.filter((user) => user.active).length,
      projects: projects.length, active_cards: active.length,
      warning_cards: active.filter((card) => pin(card) || key(card)).length,
      pin_warnings: active.filter(pin).length, key_warnings: active.filter(key).length,
      pending_recovery: pending.filter((row) => (row.purpose ?? 'PIN_RESET') === 'PIN_RESET').length,
      pending_unlock: pending.filter((row) => row.purpose === 'PIN_UNLOCK').length,
      unlock_requests: pending.filter((row) => row.purpose === 'PIN_UNLOCK').slice(0, 5).map((row) => ({ id: row.id, card_id: row.card_id, owner_username: username(row.owner_id), created_at: row.created_at })),
      recovery_requests: pending.filter((row) => (row.purpose ?? 'PIN_RESET') === 'PIN_RESET').slice(0, 5).map((row) => ({ id: row.id, card_id: row.card_id, owner_username: username(row.owner_id), created_at: row.created_at })),
      without_role: listed(people.filter((user) => user.projects.length === 0)),
      without_card: listed(people.filter((user) => user.projects.length > 0 && !active.some((card) => card.owner_id === user.id))),
      self_issued: [], deployments: byProject,
      warning_before: before, checked_at: now(),
      recent_activity: audit.filter((event) => !['auth.login', 'auth.logout', 'notification.read', 'oracle.operation.grant',
        'oracle.auth.challenge', 'oracle.auth.complete', 'oracle.pin.challenge', 'oracle.pin.proof', 'oracle.session.end',
        'oracle.decision.ticket', 'oracle.receipt.record'].includes(event.action)).slice(0, 5).map((event) => ({ id: Number(event.id), action: event.action,
        actor: event.actor, actor_username: accounts.find((user) => user.id === event.actor)?.username ?? event.actor,
        entity_type: event.entity_type, entity_id: event.entity_id, created_at: event.created_at })),
    }, { headers: responseHeaders(request) })
  })),
  http.get('/api/users', ({ request }) => admin(request, () => {
    const params = new URL(request.url).searchParams
    const query = params.get('query')?.toLowerCase() ?? ''
    const active = params.get('active')
    const offset = Number(params.get('offset') ?? 0)
    const limit = Number(params.get('limit') ?? accounts.length)
    if (!Number.isInteger(offset) || offset < 0) return invalidField(request, 'offset', 'Vị trí không hợp lệ.')
    if (params.has('limit') && (!Number.isInteger(limit) || limit < 1 || limit > 100)) {
      return invalidField(request, 'limit', 'Giới hạn từ 1 đến 100.')
    }
    const archived = params.get('archived') === 'true'
    const items = accounts.filter((account) => !!account.archived_at === archived && account.username.toLowerCase().includes(query)
      && (active === null || String(account.active) === active)).sort((a, b) => a.username.localeCompare(b.username))
    return HttpResponse.json(items.slice(offset, offset + limit).map(viewUser), { headers: responseHeaders(request) })
  })),
  http.get('/api/users/:id', ({ request, params }) => admin(request, () => {
    const account = accounts.find((item) => item.id === params.id)
    if (!account) return missing(request)
    return HttpResponse.json({ ...viewUser(account), memberships: account.memberships,
      has_active_card: cards.some((card) => card.owner_id === account.id && card.status === 'ACTIVE') },
    { headers: responseHeaders(request) })
  })),
  http.post('/api/users', ({ request }) => write(request, z.object({ username: text.regex(/^[A-Za-z0-9][A-Za-z0-9._-]*$/), password: z.string().min(10).max(1024) }).strict(),
    async ({ username, password }, actor) => {
      const salt = crypto.randomUUID()
      const hash = await credentialDigest(salt, password)
      if (accounts.some((item) => item.username === username)) {
        return failure(request, 409, 'INVALID_STATE', 'Tên đăng nhập đã tồn tại.', undefined,
          [{ field: 'username', message: 'Tên đăng nhập đã được sử dụng.' }])
      }
      const user: Me = { id: crypto.randomUUID(), username, active: true, is_admin: false, card_activation_required: false, memberships: [], projects: [], system_capabilities: [] }
      accounts.push(user)
      passwordDigests.set(user.id, { salt, hash })
      return HttpResponse.json(viewUser(user), { status: 201, headers: recordAudit(request, actor, 'user.create', 'user', user.id, null, { username }) })
    })),
  http.post('/api/users/:id/state', ({ request, params }) => write(request, z.object({ active: z.boolean() }), ({ active }, actor) => {
    const target = accounts.find((item) => item.id === params.id)
    if (!target) return missing(request)
    if (target.archived_at) return failure(request, 409, 'INVALID_STATE', 'Tài khoản đã xóa.')
    if (!active && target.id === actor.id) return failure(request, 409, 'INVALID_STATE', 'Không thể tự vô hiệu hóa.')
    target.active = active
    if (!active) for (const [token, session] of sessions) {
      if (session.user.id === target.id) sessions.delete(token)
    }
    return HttpResponse.json(viewUser(target), { headers: recordAudit(request, actor, 'user.state', 'user', target.id, null, { active }) })
  })),
  http.post('/api/users/:id/reset-password', ({ request, params }) => write(request,
    z.object({ new_password: z.string().min(10).max(1024), reason: text.min(3).max(500) }).strict(),
    async ({ new_password, reason }, actor) => {
      const target = accounts.find((user) => user.id === params.id)
      if (!target) return missing(request)
      if (target.id === actor.id || target.archived_at) return failure(request, 409, 'INVALID_STATE', 'Không thể đặt lại mật khẩu tài khoản này.')
      if (await checkPassword(target.id, new_password, mockPassword)) return invalidField(request, 'new_password', 'Mật khẩu mới phải khác mật khẩu hiện tại.')
      await storePassword(target.id, new_password)
      for (const [key, session] of sessions) if (session.user.id === target.id) sessions.delete(key)
      return new HttpResponse(null, { status: 204, headers: recordAudit(request, actor, 'user.password_reset', 'user', target.id, null, { reason }) })
    }, 'user.reset_password')),
  http.post('/api/users/:id/archive', ({ request, params }) => write(request,
    z.object({ username: text, reason: text.min(3).max(500) }).strict(),
    ({ username, reason }, actor) => {
      const target = accounts.find((user) => user.id === params.id)
      if (!target) return missing(request)
      if (target.id === actor.id || target.archived_at) return failure(request, 409, 'INVALID_STATE', 'Không thể xóa tài khoản này.')
      if (username !== target.username) return invalidField(request, 'username', 'Tên tài khoản không khớp.')
      target.active = false; target.archived_at = now()
      for (const [key, session] of sessions) if (session.user.id === target.id) sessions.delete(key)
      for (const card of cards.filter((card) => card.owner_id === target.id && card.status === 'ACTIVE')) {
        card.status = 'REVOKED'; card.revoked_at = now(); card.revoked_reason = 'Account archived: ' + reason; card.version++
        recordAudit(request, actor, 'card.revoke', 'card', card.id, null, { reason: 'account_archived', owner_id: target.id })
      }
      return new HttpResponse(null, { status: 204, headers: recordAudit(request, actor, 'user.archive', 'user', target.id, null, { reason }) })
    }, 'user.archive')),
  http.post('/api/projects', ({ request }) => write(request, nameInput, ({ name }, actor) => {
    const project: Project = { id: crypto.randomUUID(), name }
    projects.push(project)
    return HttpResponse.json(project, { status: 201, headers: recordAudit(request, actor, 'project.create', 'project', project.id, project.id, { name }) })
  })),
  http.post('/api/projects/:id/members', ({ request, params }) => write(request, z.object({ user_id: z.uuid(), role: roleInput }),
    ({ user_id, role }, actor) => membership(request, actor, String(params.id), user_id, role, false))),
  http.delete('/api/projects/:id/members/:userId/:role', ({ request, params }) => admin(request, (actor) => {
    const role = roleInput.safeParse(params.role)
    return role.success ? membership(request, actor, String(params.id), String(params.userId), role.data, true)
      : invalidFields(request, role.error)
  })),
  http.get('/api/projects/:id/apk-policy', ({ request, params }) => projectResponse(request, String(params.id), () => apkPolicies.get(String(params.id)))),
  http.post('/api/projects/:id/apk-policy/inspect', ({ request, params }) => admin(request, async () => {
    if (!projects.some((item) => item.id === String(params.id))) return missing(request)
    const bytes = await request.arrayBuffer()
    // shortcut: any zip ("PK") reads as the seed APK; the real backend parses and verifies the signer.
    if (new Uint8Array(bytes.slice(0, 2)).join() !== '80,75') return failure(request, 422, 'VALIDATION_ERROR', 'Invalid single-signer APK.')
    const { package_name, certificate_sha256, version_name, version_code } = apk
    return HttpResponse.json({ package_name, certificate_sha256, version_name, version_code,
      certificate_subject: 'CN=ReleasePass Test main,O=ReleasePass Test,C=VN', debug_certificate: false }, { headers: responseHeaders(request) })
  })),
  http.put('/api/projects/:id/apk-policy', ({ request, params }) => write(request, z.object({
    package_name: text, certificate_sha256: z.string().regex(/^[a-f0-9]{64}$/i), expected_version: z.number().int().positive().optional(),
  }), ({ package_name, certificate_sha256, expected_version }, actor) => {
    const id = String(params.id)
    if (!projects.some((item) => item.id === id)) return missing(request)
    const current = apkPolicies.get(id)
    if (current?.version !== expected_version) return failure(request, 409, 'VERSION_CONFLICT', 'Chính sách đã thay đổi.')
    const policy: ApkPolicy = { package_name, certificate_sha256: certificate_sha256.toLowerCase(), version: (current?.version ?? 0) + 1 }
    apkPolicies.set(id, policy)
    return HttpResponse.json(policy, { headers: recordAudit(request, actor, 'apk-policy.save', 'project', id, id, { ...policy }) })
  })),
  http.post('/api/projects/:id/environments', ({ request, params }) => write(request, nameInput, ({ name }, actor) => {
    const id = String(params.id)
    if (!projects.some((item) => item.id === id)) return missing(request)
    const value: Environment = { id: crypto.randomUUID(), project_id: id, name }
    environments.push(value)
    return HttpResponse.json(value, { status: 201, headers: recordAudit(request, actor, 'environment.create', 'environment', value.id, id, { name }) })
  }, '/projects/:id/environments')),
  http.post('/api/environments/:id/devices', ({ request, params }) => write(request, z.object({
    name: text, serial: z.string().regex(/^emulator-[0-9]+$/, 'Serial phải có dạng emulator-N.'),
  }), ({ name, serial }, actor) => {
    const env = environments.find((item) => item.id === params.id)
    if (!env) return missing(request)
    const device: Device = { id: crypto.randomUUID(), environment_id: env.id, name, serial, runner_id: null }
    devices.push(device)
    return HttpResponse.json(device, { status: 201, headers: recordAudit(request, actor, 'device.create', 'device', device.id, env.project_id, { name, serial }) })
  }, '/environments/:id/devices')),
  http.get('/api/runners', ({ request }) => admin(request, () =>
    HttpResponse.json(runners, { headers: responseHeaders(request) }))),
  http.post('/api/runners', ({ request }) => write(request, nameInput, ({ name }, actor) => {
    const runner: Runner = { id: crypto.randomUUID(), name, active: true, version: 1, created_at: now(), last_seen_at: null }
    runners.push(runner)
    const token = 'mock_' + crypto.randomUUID().replaceAll('-', '') + crypto.randomUUID().replaceAll('-', '')
    const headers = recordAudit(request, actor, 'runner.create', 'runner', runner.id, null, { name })
    headers.set('Cache-Control', 'no-store')
    return HttpResponse.json({ ...runner, token }, { status: 201, headers })
  }, '/runners')),
  http.post('/api/devices/:id/runner', ({ request, params }) => write(request, z.object({ runner_id: z.uuid() }), ({ runner_id }, actor) => {
    const device = devices.find((item) => item.id === params.id)
    const env = environments.find((item) => item.id === device?.environment_id)
    if (!device || !env) return missing(request)
    if (!runners.some((item) => item.id === runner_id && item.active)) return invalidField(request, 'runner_id', 'Runner không hoạt động.')
    if (jobs.some((item) => item.device_id === device.id && ['PREPARED', 'STARTED', 'UNKNOWN'].includes(item.status))) {
      return failure(request, 409, 'DEVICE_BUSY', 'Thiết bị đang bị giữ bởi lượt triển khai.')
    }
    device.runner_id = runner_id
    return HttpResponse.json(device, { headers: recordAudit(request, actor, 'device.bind-runner', 'device', device.id, env.project_id, { runner_id }) })
  })),
  http.get('/api/cards/:id/keys', ({ request, params }) => cardRead(request, String(params.id), (card) =>
    cardKeys.filter((item) => item.card_id === card.id))),
  http.post('/api/cards/:id/revoke', ({ request, params }) => write(request, z.object({ reason: text }), ({ reason }, actor) => {
    const card = cards.find((item) => item.id === params.id)
    if (!card) return missing(request)
    if (card.status !== 'ACTIVE') return failure(request, 409, 'INVALID_STATE', 'Thẻ đã bị thu hồi.')
    Object.assign(card, { status: 'REVOKED', revoked_at: now(), revoked_reason: reason, revocation_synced_to_card_at: null })
    return HttpResponse.json(card, { headers: recordAudit(request, actor, 'card.revoke', 'card', card.id, null, { reason }) })
  })),
  ...policies.map((kind) => {
    const field = kind === 'rotation' ? 'key_validity_days' : 'pin_validity_days'
    return http.post(`/api/cards/:id/${kind}-policy`, ({ request, params }) => write(request, z.object({ [field]: cardDays }),
      (data, actor) => {
        const card = cards.find((item) => item.id === params.id)
        if (!card) return missing(request)
        card[field] = data[field]
        return HttpResponse.json(card, { headers: recordAudit(request, actor, 'card.' + kind + '-policy', 'card', card.id, null, { [field]: data[field] }) })
      }))
  }),
  // shortcut: the mock chain is always intact; the backend tests cover tampering.
  http.get('/api/audit-integrity', ({ request }) => admin(request, () => HttpResponse.json(integrity(), { headers: responseHeaders(request) }))),
  http.post('/api/audit-anchors', ({ request }) => admin(request, () => {
    anchors.push(now())
    return HttpResponse.json(integrity(), { headers: responseHeaders(request) })
  })),
  http.get('/api/audit-events', ({ request }) => admin(request, () => {
    const limit = Number(new URL(request.url).searchParams.get('limit') ?? 100)
    if (!Number.isInteger(limit) || limit < 1 || limit > 500) return invalidField(request, 'limit', 'Chọn từ 1 đến 500 sự kiện.')
    const params = new URL(request.url).searchParams
    const offset = Number(params.get('offset') ?? 0)
    const query = params.get('query')?.trim().toLowerCase() ?? ''
    const prefixes = params.getAll('prefix').map((item) => item.toLowerCase())
    const project = params.get('project_id')
    const since = params.has('since') ? Number(params.get('since')) : -Infinity
    const until = params.has('until') ? Number(params.get('until')) : Infinity
    const rows = audit.filter((event) => event.created_at >= since && event.created_at < until
      && (!project || event.project_id === project)
      && (!prefixes.length || prefixes.some((prefix) => event.action.toLowerCase().startsWith(prefix)))
      && (!query || [event.action, event.entity_type, event.entity_id, event.correlation_id, event.actor, event.actor_username ?? '']
        .some((value) => value.toLowerCase().includes(query))))
    return HttpResponse.json(rows.slice(offset, offset + limit), { headers: responseHeaders(request) })
  })),
  // Registered after the literal warning routes in the browser handler list.
]

export const cardDetailHandler = http.get('/api/cards/:id', ({ request, params }) =>
  cardRead(request, String(params.id), (card) => card))
