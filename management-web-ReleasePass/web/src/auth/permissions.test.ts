import { describe, expect, it } from 'vitest'
import { accounts, projects, requests } from '@/mocks/seed'
import * as access from './permissions'

const [admin, dev, approver, otherApprover, dual, multi, adminApprover] = accounts
const [project, other] = projects
const draft = requests[1]
const pending = requests[0]

describe('project permissions', () => {
  it('allows incident creation only for the request owner or a project Approver', () => {
    expect(access.canInvestigateDeployment(dev, pending)).toBe(true)
    expect(access.canInvestigateDeployment(approver, pending)).toBe(true)
    expect(access.canInvestigateDeployment(admin, pending)).toBe(false)
    expect(access.canInvestigateDeployment(multi, pending)).toBe(false)
    expect(access.canReadInvestigation(dev, project.id)).toBe(true)
    expect(access.canReadInvestigation(dev, other.id)).toBe(false)
    expect(access.canInvestigateDeployment({ ...dev, active: false }, pending)).toBe(false)
  })
  it.each(accounts.map((account) => [account.username, account] as const))('%s can read and export P1', (_, user) => {
    expect(access.canReadProject(user, project.id)).toBe(true)
    expect(access.canExportHistory(user, project.id)).toBe(true)
    expect(access.canReadProject(user, other.id)).toBe(user.is_admin || user === multi)
    expect(access.canUploadArtifact(user, project.id)).toBe(user === dev || user === multi || user === dual)
    expect(access.canCreateRequest(user, project.id)).toBe(user === dev || user === multi || user === dual)
    expect(access.canCreateRollback(user, project.id)).toBe(user === dev || user === multi || user === dual)
    expect(access.canPrepare(user, pending, { status: 'ISSUED', effective: true })).toBe(access.hasProjectRole(user, project.id, 'APPROVER'))
    expect(access.canReadAudit(user)).toBe(user.is_admin)
    expect(access.canManageUsers(user)).toBe(user.is_admin)
    expect(access.canManageProjects(user)).toBe(user.is_admin)
    expect(access.canManageEnvironment(user)).toBe(user.is_admin)
    expect(access.canManageCards(user)).toBe(user.is_admin)
    expect(access.canReadCard(user, approver.id)).toBe(user.is_admin || user === approver)
  })

  it('scopes roles independently by project and blocks inactive accounts', () => {
    expect(access.hasProjectRole(multi, project.id, 'APPROVER')).toBe(false)
    expect(access.hasProjectRole(multi, other.id, 'APPROVER')).toBe(true)
    expect(access.canUploadArtifact(multi, other.id)).toBe(false)
    expect(access.canReadProject({ ...admin, active: false }, project.id)).toBe(false)
    expect(access.canManageUsers({ ...admin, active: false })).toBe(false)
    expect(access.hasAnyProjectRole({ ...adminApprover, active: false }, 'APPROVER')).toBe(false)
    expect(access.canReadCard(dev, approver.id)).toBe(false)
  })

  it('uses the returned capabilities even when roles and admin flag are present', () => {
    const limited = { ...adminApprover, system_capabilities: [],
      projects: adminApprover.projects.map((item) => ({ ...item, capabilities: [] })) }
    expect(access.canManageUsers(limited)).toBe(false)
    expect(access.canReadProject(limited, project.id)).toBe(false)
    expect(access.canSign(limited, { ...pending, approver_id: limited.id })).toBe(false)
    expect(access.canPrepare(limited, pending, { status: 'ISSUED', effective: true })).toBe(false)
    expect(access.canRunDeployment(limited, pending, { prepared_by: limited.id, status: 'PREPARED' })).toBe(false)
  })

  it('checks ownership, role and request states for developer actions', () => {
    for (const check of [access.canEditDraft, access.canSubmit]) {
      expect(check(dev, draft)).toBe(true)
      expect(check(dev, pending)).toBe(false)
      expect(check(multi, draft)).toBe(false)
      expect(check(admin, { ...draft, requester_id: admin.id })).toBe(false)
    }
    expect(access.canWithdraw(dev, draft)).toBe(true)
    expect(access.canWithdraw(dev, pending)).toBe(true)
    expect(access.canWithdraw(dev, { ...pending, status: 'APPROVED' })).toBe(false)
    expect(access.canWithdraw(multi, pending)).toBe(false)
    expect(access.canResubmit(dev, { ...pending, status: 'APPROVED' }, false)).toBe(true)
    expect(access.canResubmit(dev, { ...pending, status: 'APPROVED' }, true)).toBe(false)
    expect(access.canResubmit(dev, pending, false)).toBe(false)
  })

  it('requires the assigned approver and forbids self-approval', () => {
    for (const check of [access.canReject, access.canSign]) {
      expect(check(approver, pending)).toBe(true)
      expect(check(otherApprover, pending)).toBe(false)
      expect(check(admin, { ...pending, approver_id: admin.id })).toBe(false)
      expect(check(adminApprover, { ...pending, approver_id: adminApprover.id })).toBe(true)
      expect(check(approver, { ...pending, requester_id: approver.id })).toBe(false)
      expect(check(approver, { ...pending, status: 'APPROVED' })).toBe(false)
    }
  })

  it('applies eligibility and job state at prepare, handoff and administration', () => {
    expect(access.canPrepare(otherApprover, pending, { status: 'ISSUED', effective: false })).toBe(false)
    expect(access.canPrepare(otherApprover, pending, { status: 'CONSUMED', effective: false })).toBe(false)
    expect(access.canRunDeployment(otherApprover, pending, { prepared_by: otherApprover.id, status: 'PREPARED' })).toBe(true)
    expect(access.canRunDeployment(otherApprover, pending, { prepared_by: dev.id, status: 'PREPARED' })).toBe(false)
    expect(access.canRunDeployment(otherApprover, pending, { prepared_by: otherApprover.id, status: 'UNKNOWN' })).toBe(false)
    expect(access.canRunDeployment(otherApprover, pending, { prepared_by: otherApprover.id, status: 'SUCCEEDED' })).toBe(false)
    expect(access.canPrepare(dual, { ...pending, requester_id: dual.id }, { status: 'ISSUED', effective: true })).toBe(false)
    expect(access.canRunDeployment(dual, { ...pending, requester_id: dual.id }, { prepared_by: dual.id, status: 'PREPARED' })).toBe(false)
    expect(access.canEmergencyRevoke(admin, { status: 'ISSUED' })).toBe(true)
    expect(access.canEmergencyRevoke(admin, { status: 'CONSUMED' })).toBe(false)
    expect(access.canEmergencyRevoke(otherApprover, { status: 'ISSUED' })).toBe(false)
    expect(access.canMarkUnknown(admin, { status: 'STARTED' })).toBe(true)
    expect(access.canMarkUnknown(admin, { status: 'UNKNOWN' })).toBe(false)
    expect(access.canMarkUnknown(admin, { status: 'SUCCEEDED' })).toBe(false)
    expect(access.canMarkUnknown(otherApprover, { status: 'STARTED' })).toBe(false)
    expect(access.canManageAccountState(admin, admin.id, false)).toBe(false)
    expect(access.canManageAccountState(admin, dev.id, false)).toBe(true)
  })
})
