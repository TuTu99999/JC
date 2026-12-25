import { PaginatedItems } from '@/components/ui/Pagination'
import { canMarkUnknown, canPrepare, canReadInvestigation } from '@/auth/permissions'
import { ComparisonPage, VerificationPage } from '@/features/extended/EvidencePages'
import { DeploymentDetail } from '@/features/handoff/DeploymentActions'
import { extendedApi } from '@/api/endpoints/phase-six'
import { FrozenBanner } from '@/features/extended/FrozenBanner'
import { Link, NavLink } from 'react-router-dom'
import { features } from '@/config/features'
import { useEffect, useState } from 'react'
import { ApprovalActions } from '@/features/handoff/ApprovalActions'
import { pollAllowed } from '@/features/handoff/polling'
import { RequestActions } from '@/features/developer/RequestActions'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { projectsApi } from '@/api/endpoints/phase-one'
import { readApi } from '@/api/endpoints/phase-two'
import { EpochTime, QueryView, StatusBadge } from '@/components/ReadUI'
import { PageHeader } from '@/components/ui/PageHeader'
import { ArrowLeft } from 'lucide-react'
import type { Me, ReleaseRequest } from '@/types/phase-one'
import { useProjectMembers } from './useProjectMembers'
import { RequestHero, RequestOverview } from './RequestOverview'

export function RequestPage({ request, user, projectName = request.project_id, tab }: { request: ReleaseRequest; user?: Me; projectName?: string; tab?: 'compare' | 'verification' | 'history' }) {
  const { id, project_id: projectId } = request
  const client = useQueryClient()
  const [handoffPolling, setPolling] = useState(false)
  const polling = !!user && (handoffPolling || ['PENDING_APPROVAL', 'PARTIALLY_APPROVED'].includes(request.status))
  const memberName = useProjectMembers(projectId)
  const artifact = useQuery({
    queryKey: ['artifact', request.artifact_id],
    queryFn: ({ signal }) => readApi.artifact(request.artifact_id, signal),
  })
  const target = useQuery({
    queryKey: ['request-target', projectId, request.environment_id, request.device_id],
    queryFn: async ({ signal }) => {
      const [environments, devices] = await Promise.all([
        projectsApi.environments(projectId, signal),
        projectsApi.devices(request.environment_id, signal),
      ])
      return {
        environment: environments.find((item) => item.id === request.environment_id)?.name,
        device: devices.find((item) => item.id === request.device_id),
      }
    },
  })
  const approvals = useQuery({
    queryKey: ['request-approvals', id],
    queryFn: ({ signal }) => readApi.approvals(id, signal),
    refetchInterval: ({ state }) => polling && pollAllowed(state.error) ? 5000 : false,
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: ({ state }) => pollAllowed(state.error),
    refetchOnReconnect: ({ state }) => pollAllowed(state.error),
  })
  const history = useQuery({
    queryKey: ['project-history', projectId],
    queryFn: ({ signal }) => readApi.history(projectId, signal),
  })

  const group = useQuery({ queryKey: ['approval-group', id], enabled: features.dualApproval && !!request.approval_group_id,
    queryFn: ({ signal }) => extendedApi.group(id, signal),
    refetchInterval: ({ state }) => polling && pollAllowed(state.error) ? 5000 : false, refetchIntervalInBackground: false })
  const approvalsUpdatedAt = approvals.dataUpdatedAt
  useEffect(() => {
    if (!polling || !approvalsUpdatedAt) return
    void client.invalidateQueries({ queryKey: ['release-request', id] })
    void client.invalidateQueries({ queryKey: ['approval-group', id] })
    void client.invalidateQueries({ queryKey: ['release-requests', projectId] })
    void client.invalidateQueries({ queryKey: ['project-history', projectId] })
  }, [polling, approvalsUpdatedAt, id, projectId, client])

  const approval = approvals.data?.find((item) => item.effective && item.revision === request.revision && item.status === 'ISSUED')
  const usableApproval = request.approver_ids
    ? group.isSuccess && group.data.effective ? group.data.id : undefined
    : approvals.isSuccess ? approval?.id : undefined
  const deployments = history.data?.deployments.filter((item) => item.request_id === id) ?? []
  const activity = <section className="min-w-0 panel space-y-4">
    <h2 className="section-title">Nhật ký yêu cầu</h2>
      <QueryView query={history}>{(items) => {
        const relatedApprovals = items.approvals.filter((item) => item.request_id === id)
        const events = [
          { key: 'created', label: 'Tạo yêu cầu', at: request.created_at },
          ...relatedApprovals.map((item) => ({ key: item.id, label: 'Cấp lượt duyệt', at: item.issued_at })),
          ...items.revocations.filter((item) => relatedApprovals.some((approval) => approval.id === item.approval_id))
            .map((item) => ({ key: item.id, label: 'Thu hồi lượt duyệt', at: item.created_at })),
          ...items.deployments.filter((item) => item.request_id === id)
            .flatMap((item) => [
              { key: item.id + '-prepared', label: 'Chuẩn bị triển khai', at: item.prepared_at },
              ...(item.started_at === null ? [] : [{ key: item.id + '-started', label: 'Bắt đầu triển khai', at: item.started_at }]),
              ...(item.finished_at === null ? [] : [{ key: item.id + '-finished', label: 'Kết thúc triển khai', at: item.finished_at }]),
            ]),
          ...(request.updated_at > request.created_at ? [{ key: 'updated', label: 'Cập nhật yêu cầu', at: request.updated_at }] : []),
        ].sort((left, right) => right.at - left.at)
        return <PaginatedItems label="hoạt động yêu cầu" resetKey={id} as="ol" className="divide-y divide-border">{events.map((event) =>
          <li key={event.key} className="space-y-1 border-l-2 border-primary/20 py-3 pl-4">
            <p className="font-medium">{event.label}</p><p className="text-xs text-muted-foreground"><EpochTime seconds={event.at} /></p>
          </li>)}</PaginatedItems>
      }}</QueryView>
  </section>

  const actions = <QueryView query={approvals}>{(items) => user && <>
    <ApprovalActions compact request={request} user={user} approvals={items}
      onPolling={setPolling} roundInvalid={group.data?.status === 'INVALIDATED'} />
    <RequestActions compact request={request} user={user} projectName={projectName}
      roundInvalid={group.data?.status === 'INVALIDATED'}
      hasEffectiveApproval={request.approver_ids && features.dualApproval ? group.data?.effective
        : items.some((item) => item.effective && item.revision === request.revision)} />
    {usableApproval && request.status === 'APPROVED'
      && canPrepare(user, request, { status: 'ISSUED', effective: true }) &&
      <Link className="ui-button bg-primary text-white hover:bg-primary-hover" to={`/deployments?${new URLSearchParams({
        project: projectId, environment: request.environment_id, device: request.device_id, approval: usableApproval,
      })}`}>Chuẩn bị triển khai</Link>}
  </>}</QueryView>

  return <div className="space-y-6">
    <Link to={`/projects/${projectId}/requests`} className="inline-flex items-center gap-2 text-sm font-medium text-text-secondary hover:text-primary-hover">
      <ArrowLeft size={18} aria-hidden="true" />Yêu cầu phát hành</Link>
    <PageHeader title="Chi tiết yêu cầu" />
    {user && <FrozenBanner projectId={projectId} />}
    <nav aria-label="Các mục yêu cầu" className="flex flex-wrap gap-x-2 border-b border-border">
      {([['', 'Tổng quan'], ['/compare', 'So sánh APK'], ['/verification', 'Bằng chứng'], ['/history', 'Nhật ký yêu cầu']] as const)
        .map(([path, label]) => <NavLink key={path} end to={'/requests/' + id + path}
          className={({ isActive }) => `-mb-px min-h-12 border-b-2 px-4 py-3 text-sm font-semibold ${isActive
            ? 'border-primary text-primary-hover' : 'border-transparent text-text-secondary hover:text-primary-hover'}`}>{label}</NavLink>)}
    </nav>
    <div>
      <div className="min-w-0 space-y-4">
        {tab === 'history' ? activity : tab === 'compare' ? <ComparisonPage requestId={id} /> :
          tab === 'verification' ? <VerificationPage requestId={id} artifact={artifact.data} user={user}
            awaitingApproval={request.status === 'PENDING_APPROVAL' && approvals.isSuccess
              && !approvals.data.some((item) => item.revision === request.revision)} /> : <>
            <RequestOverview request={request} target={target} artifact={artifact.data} memberName={memberName} />
            {deployments.length > 0 && <section className="panel space-y-3" aria-labelledby="request-deployments">
              <h2 id="request-deployments" className="section-title">Các lần triển khai</h2>
              <PaginatedItems label="lần triển khai của yêu cầu" as="ul" className="divide-y divide-border">{deployments.map((job) =>
                <li key={job.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div className="flex flex-wrap items-center gap-3">
                    <StatusBadge status={job.status} />
                    <span className="text-sm text-text-secondary">Chuẩn bị <EpochTime seconds={job.prepared_at} />
                      {job.finished_at !== null && <> · Kết thúc <EpochTime seconds={job.finished_at} /></>}</span>
                  </div>
                  <div className="flex flex-wrap gap-4">
                    <Link className="read-link" to={`/deployments/${job.id}?project=${projectId}`}>Xem triển khai</Link>
                    {user && canReadInvestigation(user, projectId) &&
                      <Link className="read-link" to={`/deployments/${job.id}/investigation`}>Điều tra sự cố</Link>}
                  </div>
                </li>)}</PaginatedItems>
            </section>}
            {user && <PaginatedItems label="triển khai cần kiểm tra">{deployments.filter((job) => canMarkUnknown(user, job)).map((job) =>
              <DeploymentDetail key={job.id} id={job.id} user={user} projectId={projectId} deviceId={job.device_id} />)}</PaginatedItems>}
          </>}
      </div>
    </div>
    <RequestHero request={request} artifact={artifact.data}>{user ? actions : undefined}</RequestHero>
  </div>
}
