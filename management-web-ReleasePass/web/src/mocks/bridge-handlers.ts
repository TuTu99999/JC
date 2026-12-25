import { http, HttpResponse } from 'msw'
import { z } from 'zod'
import { cardIdInput, nextMockCardId } from './card-ids'
import { hasAnyProjectRole } from '@/auth/permissions'
import type { Enrollment, EnrollmentInput, ProfileChange, ProfileFields, ProfilePhoto } from '@/api/endpoints/cards'
import type { InitialProfile, LabEnrollmentResult } from '@/api/endpoints/extended/card-lab'
import type { Card, Me } from '@/types/phase-one'
import { recordAudit } from './admin-handlers'
import { authenticated, digest, failure, mutation, now, readableJson, responseHeaders, sessions, token } from './http'
import { ownerRecoveries, type RecoveryRow } from './recovery-store'
import { accounts, approvals, cards, receipts, refreshAccess } from './seed'

const missing = (request: Request) => failure(request, 404, 'NOT_FOUND', 'Không tìm thấy thao tác.')
const forbidden = (request: Request) => failure(request, 403, 'FORBIDDEN', 'Không có quyền thực hiện thao tác.')
const conflict = (request: Request) => failure(request, 409, 'INVALID_STATE', 'Trạng thái thao tác đã thay đổi.')
const reply = (request: Request, body: object) => HttpResponse.json(body, {
  headers: responseHeaders(request, { 'Cache-Control': 'no-store' }),
})
const admin = (request: Request, action: (user: Me) => Response | Promise<Response>) =>
  authenticated(request, (user) => user.system_capabilities.includes('admin.cards') ? action(user) : forbidden(request))
const hash = (value: unknown) => digest(new TextEncoder().encode(JSON.stringify(value)).buffer as ArrayBuffer)

type LabEnrollment = Enrollment & EnrollmentInput & {
  admin: Me; session: string; blankImages: Map<string, string>; connectedImage?: string
  profile?: InitialProfile; result?: LabEnrollmentResult
}
type LabChange = { view: ProfileChange; photo?: ProfilePhoto | null; version: number; consentSession?: string }
const personalOperations = new Map<string, { target: string; flow: string; session: string; expires: number; connected: boolean }>()
type PendingReceipt = Omit<(typeof receipts)[number], 'archived_at'>
const pendingReceipts = new Map<string, PendingReceipt[]>()

export function storeMockReceipt(receipt: PendingReceipt) {
  const queue = pendingReceipts.get(receipt.card_id) ?? []
  queue.push(receipt)
  pendingReceipts.set(receipt.card_id, queue)
}
const enrollments = new Map<string, LabEnrollment>()
const changes = new Map<string, LabChange>()
const savedProfiles = new Map<string, { fields: ProfileFields; employee: string; photo: ProfilePhoto | null; version: number; syncedAt: number }>()
const imageNames = new Map(cards.map((card) => [card.id,
  'Oracle ' + (accounts.find((user) => user.id === card.owner_id)?.username ?? card.id)]))
const day = 86400
const pinKeyDays = z.number().int().min(1).max(365)
const identityFields = z.object({
  display_name: z.string().trim().min(1).max(128), email: z.string().max(254).nullable(),
  department: z.string().max(128).nullable(), job_title: z.string().max(128).nullable(),
}).strict()
const photoInput = z.object({
  content_type: z.enum(['image/jpeg', 'image/png']),
  data_base64: z.base64().min(1).max(Math.ceil(32768 / 3) * 4).refine((data) => atob(data).length <= 32768),
}).strict()
const initialProfile = identityFields.extend({ employee_code: z.string().trim().min(1).max(64), photo: photoInput.nullable() })
const changeInput = z.object({ fields: identityFields.nullish(), photo: photoInput.nullish() }).strict()
  .refine((value) => !!value.fields || !!value.photo)
const demoPhoto: ProfilePhoto = {
  content_type: 'image/png',
  data_base64: 'iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAIAAAD8GO2jAAAAdklEQVR4nO3UMQ7AIAgFUAfv6FU8bHcv4eDQpa2C30YCJiR/5b9BMFy1iCY44MA7MaeYkwhwVz+zE+jbcWMOUO2goQ3w7YihDZz/BryBzNo4tA+zNGLsszsTEFxT5IynDAng7bwxBlbbGUMD+NdOGQ6YBPZuUQNGHc8hO2gmvAAAAABJRU5ErkJggg==',
}
const seededAt = now()

function profileFor(card: Card) {
  const user = accounts.find((account) => account.id === card.owner_id)
  const username = user?.username ?? ''
  return savedProfiles.get(card.id) ?? {
    fields: { display_name: username, email: username + '@example.invalid', department: 'Phát hành', job_title: 'Người kiểm duyệt' },
    employee: 'RP-' + card.owner_id.slice(-4), photo: demoPhoto, version: 3, syncedAt: seededAt,
  }
}

export const mockCardDisplayName = (card: Card) => profileFor(card).fields.display_name

async function photoDigest(photo: ProfilePhoto | null | undefined) {
  return photo ? { content_type: photo.content_type,
    sha256: await digest(Uint8Array.from(atob(photo.data_base64), (char) => char.charCodeAt(0)).buffer) } : null
}

export async function mockProfileView(card: Card) {
  const profile = profileFor(card)
  const photo = await photoDigest(profile.photo)
  return {
    ...profile.fields, employee_code: profile.employee, card_id: card.id, card_status: card.status,
    profile_version: profile.version, synced_at: profile.syncedAt, photo_content_type: photo?.content_type ?? null,
    photo_sha256: photo?.sha256 ?? null,
  }
}

export function mockPhoto(request: Request, card: Card) {
  const photo = profileFor(card).photo
  if (!photo) return missing(request)
  const bytes = Uint8Array.from(atob(photo.data_base64), (char) => char.charCodeAt(0))
  return new HttpResponse(bytes.buffer, {
    headers: responseHeaders(request, { 'Content-Type': photo.content_type, 'Cache-Control': 'no-store' }),
  })
}

function eligible(ownerId: string) {
  const owner = accounts.find((account) => account.id === ownerId)
  return owner?.active && owner.memberships.some(({ role }) => role === 'APPROVER' || role === 'DEVELOPER')
    && !cards.some((card) => card.owner_id === ownerId && card.status === 'ACTIVE')
}

function operation(id: string) {
  const op = enrollments.get(id)
  if (!op) return
  const session = sessions.get(op.session)
  return session?.user.active && session.expires > now() && op.expires_at > now() ? op : undefined
}

function enroll(request: Request, op: LabEnrollment, failPhoto: boolean) {
  if (op.result) return reply(request, { status: 'completed' })
  if (!op.connectedImage || !op.profile || !eligible(op.user_id)) return conflict(request)
  const time = now()
  cards.push({
    id: op.card_id, owner_id: op.user_id, status: 'ACTIVE', version: 1,
    revoked_at: null, revoked_reason: null, revocation_synced_to_card_at: null,
    key_version: 1, fingerprint: op.nonce, key_status: 'VALID', pin_status: 'VALID',
    pin_changed_at: time, key_expires_at: time + op.key_validity_days * day, pin_expires_at: time + op.pin_validity_days * day,
    key_validity_days: op.key_validity_days, pin_validity_days: op.pin_validity_days, last_sign_counter: '0',
  })
  const { employee_code: employee, photo, ...fields } = op.profile
  const name = op.connectedImage
  imageNames.set(op.card_id, name)
  savedProfiles.set(op.card_id, { employee, photo: failPhoto ? null : photo, fields, version: 1, syncedAt: time })
  op.result = { oracle_name: name, profile_saved: true, photo_status: photo ? failPhoto ? 'failed' : 'saved' : 'omitted' }
  op.profile = undefined
  recordAudit(request, op.admin, 'card.enroll', 'card', op.card_id, null, {})
  return reply(request, { status: 'completed' })
}

function connect(request: Request, op: LabEnrollment, image: string) {
  op.connectedImage = op.blankImages.get(image)
  if (op.connectedImage) return reply(request, { status: 'card_connected', card_state: 'blank' })
  const existing = cards.find((card) => card.id === image)
  return existing ? reply(request, { status: 'card_connected', card_state: 'issued', card_id: existing.id,
    owner_user_id: existing.owner_id }) : missing(request)
}

function changeView(change: LabChange) {
  const view = change.view
  return view.status === 'PENDING' && view.expires_at <= now() ? { ...view, status: 'EXPIRED' as const } : view
}

function consent(request: Request, id: string) {
  const change = changes.get(id)
  const session = change?.consentSession && sessions.get(change.consentSession)
  if (!change || !session || !session.user.active || session.expires <= now()
    || session.user.id !== change.view.descriptor.owner_user_id) return forbidden(request)
  const card = cards.find(({ id }) => id === change.view.card_id)
  if (!card || card.status !== 'ACTIVE' || changeView(change).status !== 'PENDING') return conflict(request)
  const current = profileFor(card)
  if (current.version !== change.version) return conflict(request)
  savedProfiles.set(card.id, { ...current, fields: change.view.fields ?? current.fields,
    photo: change.photo ?? current.photo, version: current.version + 1, syncedAt: now() })
  change.photo = null
  change.consentSession = undefined
  change.view = { ...change.view, status: 'COMPLETED', completed_at: now() }
  card.version += 1
  recordAudit(request, session.user, 'profile_change.complete', 'card', card.id, null, {})
  return reply(request, { status: 'completed' })
}

async function personalFrame(request: Request, id: string, input: { flow: string; action: string; image: string }) {
  const op = personalOperations.get(id)
  if (!op || op.flow !== input.flow || op.expires <= now()) return forbidden(request)
  const session = sessions.get(op.session)
  if (!session?.user.active || session.expires <= now()) return forbidden(request)
  const user = refreshAccess(session.user)
  if (!hasAnyProjectRole(user, 'APPROVER') && !hasAnyProjectRole(user, 'DEVELOPER')) return forbidden(request)
  if (input.action === 'wrong-owner' || input.action === 'locked') {
    op.connected = false
    return reply(request, { status: 'failed', error_code: input.action === 'locked' ? 'CARD_LOCKED' : 'CARD_OWNER_MISMATCH' })
  }
  if (input.action === 'connect') {
    const card = cards.find((item) => item.owner_id === user.id && item.status === 'ACTIVE'
      && item.id === op.target)
    if (!card) return forbidden(request)
    op.connected = true
    return reply(request, { status: 'card_connected', card_state: 'issued', card_id: card.id, owner_user_id: user.id,
      reader_name: 'Đầu đọc Oracle giả lập', image_name: imageNames.get(card.id), pin_retries_remaining: 3,
      receipt_count: pendingReceipts.get(card.id)?.length ?? 0 })
  }
  if (input.action === 'archive-receipts' && op.flow === 'connect' && op.connected) {
    const card = cards.find((item) => item.id === op.target && item.owner_id === user.id && item.status === 'ACTIVE')
    if (!card) return forbidden(request)
    const queue = pendingReceipts.get(card.id) ?? []
    const verified = queue.filter((receipt) => approvals.some((approval) => approval.card_id === receipt.card_id
      && approval.key_version === receipt.key_version && approval.sign_counter === receipt.sign_counter
      && approval.descriptor_hash === receipt.descriptor_hash && approval.signature_hex === receipt.signature_hex))
    for (const receipt of verified) {
      if (!receipts.some((archived) => archived.id === receipt.id)) receipts.unshift({ ...receipt, archived_at: now() })
    }
    const remaining = queue.filter((receipt) => !verified.includes(receipt))
    pendingReceipts.set(card.id, remaining)
    personalOperations.delete(id)
    return reply(request, { status: remaining.length ? 'unknown' : 'completed',
      card_id: card.id, owner_user_id: user.id, receipt_count: remaining.length })
  }
  if (input.action === 'completed' && op.connected) {
    personalOperations.delete(id)
    const card = cards.find((item) => item.id === op.target && item.owner_id === user.id && item.status === 'ACTIVE')
    if (!card) return forbidden(request)
    if (op.flow === 'change-pin') {
      card.pin_changed_at = now()
      card.pin_expires_at = card.pin_changed_at + card.pin_validity_days * day
      card.pin_status = 'VALID'
      card.version += 1
    }
    return reply(request, { status: 'completed' })
  }
  if (['failed', 'cancelled', 'unknown'].includes(input.action)) {
    personalOperations.delete(id)
    return reply(request, { status: input.action })
  }
  return conflict(request)
}

export const bridgeHandlers = [
  http.post('/api/mock-bridge/personal-operations', ({ request }) => authenticated(request, async (user) => {
    if (!hasAnyProjectRole(user, 'APPROVER') && !hasAnyProjectRole(user, 'DEVELOPER')) return forbidden(request)
    const input = z.discriminatedUnion('flow', [
      z.object({ flow: z.enum(['connect', 'change-pin']), id: cardIdInput }),
    ])
      .safeParse(await request.json().catch(() => null))
    if (!input.success) return conflict(request)
    const { flow, id: target } = input.data
    if (!cards.some((card) => card.id === target && card.owner_id === user.id)) return forbidden(request)
    const id = crypto.randomUUID()
    personalOperations.set(id, { flow, target, session: token(request), expires: now() + 300, connected: false })
    return reply(request, { id })
  })),
  http.post('/api/cards/enrollments', ({ request }) => admin(request, async (actor) => {
    const input = z.object({ user_id: z.uuid(), key_validity_days: pinKeyDays, pin_validity_days: pinKeyDays })
      .safeParse(await request.json())
    if (!input.success || !eligible(input.data.user_id)) return conflict(request)
    const nonce = Array.from(crypto.getRandomValues(new Uint8Array(32)), (byte) => byte.toString(16).padStart(2, '0')).join('')
    const view = { id: crypto.randomUUID(), card_id: nextMockCardId(), user_id: input.data.user_id,
      nonce, expires_at: now() + 300 }
    enrollments.set(view.id, { ...view, ...input.data, admin: actor, session: token(request),
      blankImages: new Map([['blank', 'Thẻ mới']]) })
    return reply(request, view)
  })),
  http.put('/api/mock-bridge/enrollments/:op/profile', ({ request, params }) => admin(request, async (actor) => {
    const op = operation(String(params.op))
    if (!op || op.admin.id !== actor.id) return forbidden(request)
    if (!op.connectedImage || op.result) return conflict(request)
    const input = initialProfile.safeParse(await request.json())
    if (!input.success) return failure(request, 422, 'VALIDATION_ERROR', 'Hồ sơ không hợp lệ.')
    op.profile = input.data
    return new HttpResponse(null, { status: 204, headers: responseHeaders(request) })
  })),
  http.get('/api/mock-bridge/enrollments/:op/result', ({ request, params }) => admin(request, (actor) => {
    const op = enrollments.get(String(params.op))
    return op?.result && op.admin.id === actor.id ? reply(request, op.result) : missing(request)
  })),
  http.get('/api/mock-bridge/cards/:id/profile', ({ request, params }) => admin(request, async () => {
    const card = cards.find(({ id }) => id === params.id)
    return card ? reply(request, { profile: await mockProfileView(card), oracle_name: imageNames.get(card.id) }) : missing(request)
  })),
  http.get('/api/mock-bridge/operations/:op', ({ request, params }) => {
    if (personalOperations.has(String(params.op))) return reply(request, [])
    if (!operation(String(params.op))) return forbidden(request)
    return reply(request, cards.map((card) => ({ id: card.id, label: `${imageNames.get(card.id)} · đã cấp cho ${accounts.find((user) => user.id === card.owner_id)?.username}` })))
  }),
  http.post('/api/mock-bridge/operations/:op/images', ({ request, params }) => {
    const op = operation(String(params.op))
    if (!op || op.result) return forbidden(request)
    const id = crypto.randomUUID()
    const name = 'Thẻ mới ' + (op.blankImages.size + 1)
    op.blankImages.set(id, name)
    return reply(request, { id, label: name + ' · chưa cấp' })
  }),
  http.post('/api/mock-bridge/operations/:op', async ({ request, params }) => {
    const id = String(params.op)
    const parsed = z.object({ flow: z.string(), action: z.string(), image: z.string(), fail_photo: z.boolean() })
      .safeParse(await request.json().catch(() => null))
    if (!parsed.success) return failure(request, 422, 'VALIDATION_ERROR', 'Thao tác mock không hợp lệ.')
    const input = parsed.data
    if (input.flow === 'reset-pin' || input.flow === 'unlock-pin') {
      const recovery = recoveryIntents.get(id)
      if (!recovery || (!sessions.get(recovery.session)?.user.is_admin && !recovery.ownerRequest)
        || (recovery.purpose ?? 'PIN_RESET') !== (input.flow === 'unlock-pin' ? 'PIN_UNLOCK' : 'PIN_RESET')) return forbidden(request)
      const target = cards.find((card) => card.id === recovery.cardId && card.status === 'ACTIVE')
      if (!target) return conflict(request)
      if (input.action === 'connect') return reply(request, { status: 'card_connected', card_id: target.id, owner_user_id: target.owner_id, card_state: 'locked' })
      if (input.action === 'completed') {
        if (input.flow === 'reset-pin') {
          target.pin_changed_at = now(); target.pin_expires_at = now() + target.pin_validity_days * 86400
          for (const approval of approvals.filter((approval) => approval.card_id === target.id && approval.status === 'ISSUED')) approval.status = 'INVALIDATED'
        }
        target.version++
        recordAudit(request, sessions.get(recovery.session)!.user, input.flow === 'unlock-pin' ? 'card.pin_unlocked' : 'card.pin_reset_completed', 'card', target.id, null, {})
        if (recovery.ownerRequest) { const row = ownerRecoveries.get(recovery.ownerRequest); if (row) row.status = 'COMPLETED' }
        recoveryIntents.delete(id)
        return reply(request, { status: 'completed', card_id: target.id })
      }
      return reply(request, { status: input.action })
    }
    if (personalOperations.has(id)) return personalFrame(request, id, input)
    const op = operation(id)
    if (input.flow === 'profile-consent') {
      if (input.action === 'completed') return consent(request, id)
    } else if (!op) return forbidden(request)
    if (input.action === 'wrong-owner' || input.action === 'locked') {
      if (op) op.connectedImage = undefined
      const other = cards.find((card) => card.owner_id !== op?.user_id && card.status === 'ACTIVE')
      return reply(request, { status: input.flow === 'connect' ? 'card_connected' : 'failed',
        error_code: input.action === 'locked' ? 'CARD_LOCKED' : 'CARD_OWNER_MISMATCH',
        card_id: other?.id, owner_user_id: other?.owner_id, card_state: input.action === 'locked' ? 'locked' : 'issued' })
    }
    if (op && input.flow === 'connect' && input.action === 'connect') return connect(request, op, input.image)
    if (op && input.flow === 'enroll' && input.action === 'completed') return enroll(request, op, input.fail_photo)
    if (['completed', 'failed', 'cancelled', 'unknown'].includes(input.action)) return reply(request, { status: input.action })
    return missing(request)
  }),
  http.post('/api/cards/:id/profile-changes', ({ request, params }) => authenticated(request, (actor) =>
    mutation(request, actor, '/cards/:id/profile-changes', async (bytes) => {
      const card = cards.find(({ id }) => id === params.id)
      if (!card) return missing(request)
      if (card.owner_id !== actor.id && !actor.system_capabilities.includes('admin.cards')) return forbidden(request)
      if (card.status !== 'ACTIVE' || !accounts.some((user) => user.id === card.owner_id && user.active)) return conflict(request)
      const input = changeInput.safeParse(readableJson(bytes))
      if (!input.success) return failure(request, 422, 'VALIDATION_ERROR', 'Thay đổi hồ sơ không hợp lệ.')
      const { fields = null, photo = null } = input.data
      const version = profileFor(card).version
      const photoInfo = await photoDigest(photo)
      const content_hash = await hash({ fields, photo: photoInfo })
      const expires_at = now() + 600
      const descriptor = { domain: 'releasepass.profile_change.v1' as const, card_id: card.id, key_version: card.key_version,
        content_hash, nonce: await hash(crypto.randomUUID()), expires_at, owner_user_id: card.owner_id }
      const view: ProfileChange = { id: crypto.randomUUID(), card_id: card.id, created_by: actor.id, content_hash,
        fields, photo: photoInfo, status: 'PENDING', expires_at, completed_at: null, descriptor, descriptor_hash: await hash(descriptor) }
      changes.set(view.id, { view, photo, version })
      recordAudit(request, actor, 'profile_change.create', 'card', card.id, null, { content_hash })
      return reply(request, view)
    }))),
  http.get('/api/cards/:id/profile-changes', ({ request, params }) => authenticated(request, (actor) => {
    const card = cards.find(({ id }) => id === params.id)
    if (!card) return missing(request)
    if (card.owner_id !== actor.id && !actor.system_capabilities.includes('admin.cards')) return forbidden(request)
    return reply(request, [...changes.values()].map(changeView)
      .filter((change) => change.card_id === card.id && change.status === 'PENDING')
      .sort((left, right) => left.expires_at - right.expires_at || left.id.localeCompare(right.id)))
  })),
  http.get('/api/profile-changes/:id', ({ request, params }) => authenticated(request, (actor) => {
    const change = changes.get(String(params.id))
    if (!change) return missing(request)
    return change.view.descriptor.owner_user_id === actor.id
      || (change.view.created_by === actor.id && actor.system_capabilities.includes('admin.cards'))
      ? reply(request, changeView(change)) : forbidden(request)
  })),
  http.post('/api/mock-bridge/profile-changes/:id/authorize', ({ request, params }) => authenticated(request, (actor) => {
    const change = changes.get(String(params.id))
    if (!change || change.view.descriptor.owner_user_id !== actor.id) return forbidden(request)
    if (changeView(change).status !== 'PENDING') return conflict(request)
    change.consentSession = token(request)
    return new HttpResponse(null, { status: 204, headers: responseHeaders(request) })
  })),
]

const recoveryIntents = new Map<string, { cardId: string; session: string; ownerRequest?: string; purpose?: 'PIN_RESET' | 'PIN_UNLOCK' }>()
bridgeHandlers.push(http.post('/api/oracle/cards/:cardId/pin-resets', ({ request, params }) => authenticated(request, async (user) => {
  if (!user.is_admin) return forbidden(request)
  const card = cards.find((card) => card.id === params.cardId && card.status === 'ACTIVE')
  if (!card) return conflict(request)
  return mutation(request, user, 'card.pin_reset', async (bytes) => {
    const data = readableJson(bytes)
    if (!data || typeof data !== 'object' || !('reason' in data) || typeof data.reason !== 'string' || data.reason.trim().length < 3) return failure(request, 422, 'VALIDATION_ERROR', 'Nhập lý do.')
    const id = crypto.randomUUID()
    recoveryIntents.set(id, { cardId: card.id, session: token(request) })
    recordAudit(request, user, 'card.pin_reset_requested', 'card', card.id, null, { reason: data.reason })
    return HttpResponse.json({ id, card_id: card.id, expires_at: now() + 300 }, { headers: responseHeaders(request) })
  })
})))


bridgeHandlers.push(
  http.get('/api/oracle/cards/:id/recovery-capability', ({ request, params }) => authenticated(request, (user) => {
    const card = cards.find((c) => c.id === params.id)
    if (!card || (!user.is_admin && card.owner_id !== user.id)) return forbidden(request)
    return reply(request, { supported: true, unlock_supported: true })
  })),
  http.get('/api/oracle/pin-recovery-requests', ({ request }) => authenticated(request, (user) => {
    const q = new URL(request.url).searchParams
    const all = [...ownerRecoveries.values()].filter((r) => (user.is_admin || r.owner_id === user.id) && (!q.get('card_id') || r.card_id === q.get('card_id'))).reverse()
    const rows = all.filter((row) => !q.get('purpose') || (row.purpose ?? 'PIN_RESET') === q.get('purpose'))
    const active = all.find((row) => ['PENDING','APPROVED','ISSUED'].includes(row.status))
    const offset = Number(q.get('offset') || 0)
    return reply(request, { items: rows.slice(offset, offset + 10), has_more: rows.length > offset + 10, active_purpose: active ? active.purpose ?? 'PIN_RESET' : null })
  })),
  http.post('/api/oracle/cards/:id/pin-recovery-requests', ({ request, params }) => authenticated(request, (user) => mutation(request, user, 'owner.recovery.create', async (bytes) => {
    const card = cards.find((c) => c.id === params.id && c.owner_id === user.id)
    if (!card) return forbidden(request)
    if ([...ownerRecoveries.values()].some((r) => r.card_id === card.id && ['PENDING','APPROVED','ISSUED'].includes(r.status))) return conflict(request)
    const input = z.object({ reason: z.string().min(3), purpose: z.enum(['PIN_RESET','PIN_UNLOCK']).default('PIN_RESET') }).safeParse(readableJson(bytes))
    if (!input.success) return conflict(request)
    const row: RecoveryRow = { purpose: input.data.purpose, id: crypto.randomUUID(), card_id: card.id, owner_id: user.id, admin_id: null, reason: input.data.reason, status: 'PENDING', version: 1, created_at: now(), expires_at: now() + 86400 }
    ownerRecoveries.set(row.id, row)
    return reply(request, row)
  }))),
  http.post('/api/oracle/pin-recovery-requests/:id/decision', ({ request, params }) => authenticated(request, (user) => mutation(request, user, 'owner.recovery.decision', async (bytes) => {
    const row = ownerRecoveries.get(String(params.id))
    if (!row || !user.is_admin || row.owner_id === user.id) return forbidden(request)
    const input = z.object({ expected_version: z.number(), approve: z.boolean() }).safeParse(readableJson(bytes))
    if (!input.success || row.status !== 'PENDING' || input.data.expected_version !== row.version) return conflict(request)
    row.status = input.data.approve ? 'APPROVED' : 'REJECTED'; row.admin_id = user.id; row.version++; row.expires_at = now() + 900
    return reply(request, row)
  }))),
  http.post('/api/oracle/pin-recovery-requests/:id/open', ({ request, params }) => authenticated(request, (user) => mutation(request, user, 'owner.recovery.open', async () => {
    const row = ownerRecoveries.get(String(params.id))
    if (!row || row.owner_id !== user.id) return forbidden(request)
    if (!['APPROVED','ISSUED'].includes(row.status) || row.expires_at <= now()) return conflict(request)
    const id = crypto.randomUUID(); row.status = 'ISSUED'
    recoveryIntents.set(id, { cardId: row.card_id, session: token(request), ownerRequest: row.id, purpose: row.purpose ?? 'PIN_RESET' })
    return reply(request, { id, card_id: row.card_id, expires_at: row.expires_at, resume_only: false, purpose: row.purpose ?? 'PIN_RESET' })
  }))),
)
