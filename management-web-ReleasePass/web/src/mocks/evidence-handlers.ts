import { http, HttpResponse } from 'msw'
import type { Comparison, Verification } from '@/types/extended'
import type { ReleaseRequest } from '@/types/phase-one'
import { apkAssets } from './apk-assets'
import { apkPolicies } from './admin-handlers'
import { authenticated, canRead, digest, failure, mutation, now, responseHeaders } from './http'
import { controlFor, currentDeployment, effectiveApproval, groupFor } from './release-state'
import { approvals, cards, mockArtifacts, requests } from './seed'

const artifactOf = (id?: string) => mockArtifacts.find((entry) => entry.artifact.id === id)?.artifact

export async function comparisonFor(item: ReleaseRequest): Promise<Comparison | undefined> {
  const current = currentDeployment(item.device_id)
  const baseline = artifactOf(requests.find((entry) => entry.id === current?.request_id)?.artifact_id) ?? null
  const proposed = artifactOf(item.artifact_id)
  if (!proposed) return undefined
  const policy = apkPolicies.get(item.project_id)
  const differ = (left: string[], right: string[]) => left.filter((entry) => !right.includes(entry))
  const comparison_version = await digest(new TextEncoder().encode(JSON.stringify([
    current?.id ?? null, proposed.sha256, item.id, item.revision, policy?.version ?? 0,
  ])).buffer as ArrayBuffer)
  return { base_deployment_id: current?.id ?? null, baseline, proposed, comparison_version,
    permissions_added: baseline ? differ(proposed.permissions, baseline.permissions) : [],
    permissions_removed: baseline ? differ(baseline.permissions, proposed.permissions) : [],
    policy_warnings: !policy || policy.package_name !== proposed.package_name || policy.certificate_sha256 !== proposed.certificate_sha256
      ? ['Package hoặc chứng chỉ cần đối chiếu với chính sách dự án.'] : [],
  }
}

export const signedDescriptors = new Map<string, Verification['evidence'][number]['descriptor']>()
export function descriptorFor(item: ReleaseRequest, hash: string, compare?: Comparison, proof?: Pick<Verification['evidence'][number]['descriptor'], 'approver_user_id' | 'card_id' | 'key_version' | 'expires_at'>): Verification['evidence'][number]['descriptor'] {
  const group = groupFor(item)
  const artifact = artifactOf(item.artifact_id)
  return { domain: 'releasepass.decision.v1', challenge_id: item.id, nonce: '00'.repeat(32),
    artifact_id: item.artifact_id, package_name: artifact?.package_name ?? '',
    version_code: artifact?.version_code ?? '0', certificate_sha256: artifact?.certificate_sha256 ?? '',
    approver_user_id: item.approver_id ?? '', card_id: '', key_version: 1, expires_at: now() + 300,
    ...proof, request_id: item.id, project_id: item.project_id, revision: item.revision, action: item.action,
    device_id: item.device_id, environment_id: item.environment_id, artifact_sha256: hash,
    base_deployment_id: compare?.base_deployment_id ?? item.base_deployment_id,
    comparison_version: compare?.comparison_version, policy_hash: group?.policy_hash, approval_group_id: group?.id }
}

async function verificationFor(item: ReleaseRequest, supplied?: ArrayBuffer): Promise<Verification> {
  const artifact = artifactOf(item.artifact_id)
  const signed = approvals.filter((entry) => entry.request_id === item.id && entry.revision === item.revision)
  const group = groupFor(item)
  const compare = await comparisonFor(item)
  const check = (ok: boolean, reason: string) => ({ ok, reason: ok ? null : reason })
  const current = mockArtifacts.find((entry) => entry.artifact.id === item.artifact_id)
  let actual = supplied
  if (!actual && current && apkAssets[current.file]) actual = await (await fetch(apkAssets[current.file])).arrayBuffer()
  const evidence = signed.map((entry) => ({
    descriptor: signedDescriptors.get(entry.id) ?? descriptorFor(item, artifact?.sha256 ?? '', undefined, {
      approver_user_id: entry.approver_id, card_id: entry.card_id, key_version: entry.key_version, expires_at: entry.expires_at,
    }),
    descriptor_hash: entry.descriptor_hash, artifact_sha256: artifact?.sha256 ?? '',
    key_version: entry.key_version, fingerprint: cards.find(({ id }) => id === entry.card_id)?.fingerprint ?? '',
    sign_counter: entry.sign_counter, signature_hex: entry.signature_hex,
  }))
  const hasSignature = signed.length > 0
  const results = {
    signature_valid: check(hasSignature && signed.every((entry) => !!entry.signature_hex), 'Chưa có chữ ký trong revision hiện tại.'),
    descriptor_matches_request: check(hasSignature && evidence.every(({ descriptor }) => descriptor.revision === item.revision
      && descriptor.artifact_sha256 === artifact?.sha256 && descriptor.device_id === item.device_id
      && descriptor.request_id === item.id && descriptor.project_id === item.project_id
      && descriptor.environment_id === item.environment_id && descriptor.action === item.action
      && (!descriptor.comparison_version || descriptor.comparison_version === compare?.comparison_version)), 'Descriptor khác bản yêu cầu hoặc bản nền hiện tại.'),
    artifact_hash_valid: check(!!actual && await digest(actual) === artifact?.sha256, 'SHA-256 của bản kiểm tra khác APK đã đăng ký.'),
    quorum_met: check(group ? group.signed_count === group.required_count : hasSignature && !item.approver_ids, 'Chưa đủ người duyệt.'),
    card_key_pin_valid: check(hasSignature && signed.every((approval) => {
      const card = cards.find((entry) => entry.id === approval.card_id)
      return !!card && card.status === 'ACTIVE' && card.key_expires_at > now() && card.pin_expires_at > now()
    }), 'Thẻ, khóa hoặc PIN chưa hợp lệ.'),
    approval_status: check(group ? group.effective : signed.some((approval) => effectiveApproval(approval, item)), 'Quyền triển khai chưa có hiệu lực.'),
    project_frozen: check(!controlFor(item.project_id).frozen, 'Dự án đang khóa phát hành.'),
  }
  return { ...results, checked_at: now(), can_deploy: !supplied && Object.values(results).every(({ ok }) => ok), evidence }
}

function requestRead(request: Request, id: string, read: (item: ReleaseRequest) => Promise<Response>) {
  return authenticated(request, (user) => {
    const item = requests.find((entry) => entry.id === id)
    return item && canRead(user, item.project_id) ? read(item) : failure(request, 403, 'FORBIDDEN', 'Không có quyền đọc yêu cầu.')
  })
}
export const evidenceHandlers = [
  http.get('/api/release-requests/:id/comparison', ({ request, params }) => requestRead(request, String(params.id), async (item) => {
    const comparison = await comparisonFor(item)
    return comparison ? HttpResponse.json(comparison, { headers: responseHeaders(request) })
      : failure(request, 404, 'NOT_FOUND', 'Thiếu APK để so sánh.')
  })),
  http.get('/api/release-requests/:id/verification', ({ request, params }) => requestRead(request, String(params.id), async (item) =>
    HttpResponse.json(await verificationFor(item), { headers: responseHeaders(request) }))),
  ...(import.meta.env.DEV ? [http.post('/api/release-requests/:id/verification-tests', ({ request, params }) =>
    authenticated(request, (user) => {
      const item = requests.find((entry) => entry.id === params.id)
      if (!item || !canRead(user, item.project_id)) return failure(request, 403, 'FORBIDDEN', 'Không có quyền kiểm chứng.')
      if (request.headers.get('Content-Type') !== 'application/octet-stream') {
        return failure(request, 422, 'VALIDATION_ERROR', 'Gửi bản sao dạng application/octet-stream.')
      }
      return mutation(request, user, '/release-requests/:id/verification-tests', async (bytes) => {
        if (bytes.byteLength > 104857600) return failure(request, 413, 'APK_TOO_LARGE', 'Bản sao vượt 100 MiB.')
        return HttpResponse.json(await verificationFor(item, bytes), { headers: responseHeaders(request) })
      })
    }))] : []),
]
