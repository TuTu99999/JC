import { hasProjectRole } from '@/auth/permissions'
import type { ApprovalGroup, ApprovalPolicy, ReleaseControl } from '@/types/extended'
import type { ReleaseRequest } from '@/types/phase-one'
import type { ApprovalRecord } from '@/types/phase-two'
import { now } from './http'
import { accounts, approvals, cards, environments, jobs } from './seed'

export const policies = new Map<string, ApprovalPolicy>()
export const controls = new Map<string, ReleaseControl>()
type Round = { id: string; revision: number; policyVersion: number; invalidated: boolean }
export const rounds = new Map<string, Round>()

export function policyFor(projectId: string): ApprovalPolicy {
  const saved = policies.get(projectId)
  return { project_id: projectId, policy_version: saved?.policy_version ?? 1,
    environments: environments.filter((item) => item.project_id === projectId).map((item) => ({
      environment_id: item.id, required_approvals: saved?.environments.find((entry) => entry.environment_id === item.id)?.required_approvals ?? 1,
    })) }
}
export function controlFor(projectId: string): ReleaseControl {
  return controls.get(projectId) ?? { project_id: projectId, frozen: false, version: 1, reason: null, changed_at: null, changed_by: null }
}
export const approverIds = (item: ReleaseRequest) => item.approver_ids ?? (item.approver_id ? [item.approver_id] : [])
export function requiredFor(projectId: string, environmentId: string) {
  return policyFor(projectId).environments.find((entry) => entry.environment_id === environmentId)?.required_approvals ?? 1
}
export function beginRound(item: ReleaseRequest) {
  if (item.approver_ids) rounds.set(item.id, { id: crypto.randomUUID(), revision: item.revision,
    policyVersion: policyFor(item.project_id).policy_version, invalidated: false })
}
export function effectiveApproval(approval: ApprovalRecord, item: ReleaseRequest) {
  const card = cards.find((entry) => entry.id === approval.card_id)
  const approver = accounts.find((entry) => entry.id === approval.approver_id)
  return approval.status === 'ISSUED' && approval.effective && approval.revision === item.revision && approval.expires_at > now()
    && card?.status === 'ACTIVE' && card.key_expires_at > now() && card.pin_expires_at > now()
    && !!approver && hasProjectRole(approver, item.project_id, 'APPROVER')
}
export function groupFor(item: ReleaseRequest): ApprovalGroup | null {
  const round = rounds.get(item.id)
  if (!round || round.revision !== item.revision) return null
  const ids = approverIds(item)
  const signed = approvals.filter((approval) => approval.request_id === item.id && approval.revision === item.revision)
  const valid = signed.filter((approval) => effectiveApproval(approval, item))
  const members = ids.map((approver_id) => {
    const approval = signed.find((entry) => entry.approver_id === approver_id)
    return { approver_id, approval_id: approval?.id ?? null, expires_at: approval?.expires_at ?? null }
  })
  const consumed = signed.length === ids.length && signed.every((approval) => approval.status === 'CONSUMED')
  const invalid = round.invalidated || signed.some((approval) => approval.status !== 'CONSUMED' && !effectiveApproval(approval, item))
  const effective = !invalid && !consumed && !controlFor(item.project_id).frozen && item.status === 'APPROVED'
    && valid.length === ids.length && new Set(valid.map(({ card_id }) => card_id)).size === ids.length
  const status: ApprovalGroup['status'] = consumed ? 'CONSUMED' : invalid ? 'INVALIDATED'
    : signed.length === ids.length ? 'APPROVED' : signed.length ? 'PARTIALLY_APPROVED' : 'PENDING'
  return { id: round.id, request_id: item.id, revision: round.revision, required_count: ids.length === 2 ? 2 : 1,
    signed_count: signed.length, policy_hash: String(round.policyVersion).padStart(64, '0'), members, status, effective,
    effective_reasons: effective ? [] : [invalid || consumed ? 'APPROVAL_GROUP_INVALID' : 'QUORUM_NOT_MET'] }
}
export function currentDeployment(deviceId: string) {
  return jobs.filter((job) => job.device_id === deviceId && job.status === 'SUCCEEDED')
    .sort((left, right) => (right.finished_at ?? 0) - (left.finished_at ?? 0))[0]
}
