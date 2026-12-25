import type { components } from '@/types/generated/api'
import type { Approval, Job, Me, ReleaseRequest, Role } from '@/types/phase-one'

type RequestAccess = Pick<ReleaseRequest, 'project_id' | 'requester_id' | 'approver_id' | 'status' | 'approver_ids' | 'approval_round_invalidated'>

export function hasProjectRole(user: Me, projectId: string, role: Role): boolean {
  return user.active && user.projects.some((item) => item.project_id === projectId && item.roles.includes(role))
}

export function hasAnyProjectRole(user: Me, role: Role): boolean {
  return user.active && user.projects.some((item) => item.roles.includes(role))
}

type Action = components['schemas']['Action']

export const hasProjectCapability = (user: Me, projectId: string, action: Action) =>
  user.active && user.projects.some((project) => project.project_id === projectId && project.capabilities.includes(action))
export const hasSystemCapability = (user: Me, action: Action) =>
  user.active && user.system_capabilities.includes(action)

export const canReadProject = (user: Me, projectId: string) => hasProjectCapability(user, projectId, 'project.read')
export const canUploadArtifact = (user: Me, projectId: string) => hasProjectCapability(user, projectId, 'artifact.upload')
export const canArchiveArtifact = (user: Me, artifact: { project_id: string; uploaded_by: string }) =>
  user.active && (user.is_admin || (user.id === artifact.uploaded_by
    && hasProjectCapability(user, artifact.project_id, 'artifact.archive_own')))
export const canCreateRequest = (user: Me, projectId: string) => hasProjectCapability(user, projectId, 'request.manage_own')
export const canCreateRollback = canCreateRequest
export const canReadInvestigation = (user: Me, projectId: string) => hasProjectCapability(user, projectId, 'diagnostics.read')
export const canInvestigateDeployment = (user: Me, request: Pick<ReleaseRequest, 'project_id' | 'requester_id'>) =>
  hasProjectCapability(user, request.project_id, 'diagnostics.create')
  && (hasProjectCapability(user, request.project_id, 'request.review')
    || (request.requester_id === user.id && canCreateRequest(user, request.project_id)))
export const canExportHistory = (user: Me, projectId: string) => hasProjectCapability(user, projectId, 'history.export')

const ownsDeveloperRequest = (user: Me, request: RequestAccess) =>
  request.requester_id === user.id && canCreateRequest(user, request.project_id)
export const canEditDraft = (user: Me, request: RequestAccess) =>
  ownsDeveloperRequest(user, request) && request.status === 'DRAFT'
export const canSubmit = canEditDraft
export const canWithdraw = (user: Me, request: RequestAccess) =>
  ownsDeveloperRequest(user, request) && ['DRAFT', 'PENDING_APPROVAL'].includes(request.status)
export const canResubmit = (user: Me, request: RequestAccess, hasEffectiveApproval: boolean) =>
  ownsDeveloperRequest(user, request) && (request.status === 'APPROVED' || request.approval_round_invalidated === true) && !hasEffectiveApproval

export const isEligibleApprover = (user: Me, request: RequestAccess) =>
  user.id !== request.requester_id && hasProjectCapability(user, request.project_id, 'request.review')
export const isAssignedApprover = (user: Me, request: RequestAccess) =>
  request.approver_ids?.length ? request.approver_ids.includes(user.id) : user.id === request.approver_id
export const canReject = (user: Me, request: RequestAccess) =>
  isEligibleApprover(user, request) && isAssignedApprover(user, request) && !request.approval_round_invalidated
  && ['PENDING_APPROVAL', 'PARTIALLY_APPROVED'].includes(request.status)
export const canSign = canReject
export const canOpenSigning = (user: Me, request: RequestAccess) =>
  isEligibleApprover(user, request) && isAssignedApprover(user, request)
export const canCancelApproval = (
  user: Me, request: RequestAccess & Pick<ReleaseRequest, 'revision'>, approval: Pick<Approval, 'status' | 'approver_id' | 'revision'>,
) => canOpenSigning(user, request) && approval.revision === request.revision
  && approval.approver_id === user.id && ['ISSUED', 'INVALIDATED'].includes(approval.status)

type DeploymentRequest = Pick<ReleaseRequest, 'project_id' | 'requester_id'>

export const canPrepareDeployment = (user: Me, projectId: string) => hasProjectCapability(user, projectId, 'deployment.prepare')
export const canPrepare = (user: Me, request: DeploymentRequest, approval: Pick<Approval, 'status' | 'effective'>) =>
  canPrepareDeployment(user, request.project_id) && request.requester_id !== user.id
  && approval.status === 'ISSUED' && approval.effective
export const canRunDeployment = (user: Me, request: DeploymentRequest, job: Pick<Job, 'status' | 'prepared_by'>) =>
  hasProjectCapability(user, request.project_id, 'deployment.run_own') && request.requester_id !== user.id
  && job.prepared_by === user.id && job.status === 'PREPARED'

export const canManageUsers = (user: Me) => hasSystemCapability(user, 'admin.users')
export const canManageProjects = (user: Me) => hasSystemCapability(user, 'admin.projects')
export const canManageEnvironment = (user: Me) => hasSystemCapability(user, 'admin.environments')
export const canManageCards = (user: Me) => hasSystemCapability(user, 'admin.cards')
export const canReadAudit = (user: Me) => hasSystemCapability(user, 'admin.audit')
export const canManageAccountState = (user: Me, targetId: string, active: boolean) =>
  canManageUsers(user) && (active || targetId !== user.id)
export const canReadCard = (user: Me, ownerId: string) =>
  user.active && (user.id === ownerId || canManageCards(user))
export const canEmergencyRevoke = (user: Me, approval: Pick<Approval, 'status'>) =>
  hasSystemCapability(user, 'admin.emergency_revoke') && approval.status === 'ISSUED'
export const canMarkUnknown = (user: Me, job: Pick<Job, 'status'>) =>
  hasSystemCapability(user, 'admin.mark_unknown') && job.status === 'STARTED'
