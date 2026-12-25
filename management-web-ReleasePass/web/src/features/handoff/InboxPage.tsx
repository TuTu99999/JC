import { useQueries, useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { handoffApi } from '@/api/endpoints/handoff'
import { projectsApi } from '@/api/endpoints/phase-one'
import { extendedApi } from '@/api/endpoints/phase-six'
import { canSign, hasProjectRole } from '@/auth/permissions'
import { EmptyState, LoadingSkeleton, ReadError, ReadPage, ReadTable } from '@/components/ReadUI'
import { formatEpochSeconds } from '@/lib/format'
import { useReleaseControl } from '@/features/extended/release-queries'
import { useProjectMembers } from '@/features/read/useProjectMembers'
import type { Me, ReleaseRequest } from '@/types/phase-one'
import { pollAllowed } from './polling'
import { apkWarning } from './signing-labels'

export function InboxPage({ user }: { user: Me }) {
  const [search] = useSearchParams()
  const selected = search.get('project')
  const projects = user.projects.filter(({ project_id }) => (!selected || selected === project_id) && hasProjectRole(user, project_id, 'APPROVER'))
  const queries = useQueries({ queries: projects.map(({ project_id }) => ({
    queryKey: ['release-requests', project_id, 'inbox', user.id],
    queryFn: ({ signal }: { signal: AbortSignal }) => handoffApi.inbox(project_id, signal),
    refetchInterval: ({ state }: { state: { error: Error | null } }) => pollAllowed(state.error) ? 10000 : false,
    refetchIntervalInBackground: false,
  })) })
  const rows = queries.flatMap((query, index) => query.error ? [] : (query.data ?? [])
    .filter((item) => canSign(user, item) && item.approval_group?.status !== 'INVALIDATED'
      && !item.signed_approver_ids?.includes(user.id)
      && !item.approval_group?.members.some((member) => member.approver_id === user.id && member.approval_id))
    .map((request) => ({ request, project: projects[index].project_name })))
    .sort((a, b) => a.request.updated_at - b.request.updated_at || a.request.id.localeCompare(b.request.id))
  const now = Date.now()

  return <ReadPage title="Hàng chờ duyệt">
    <section className="panel space-y-3">
      {queries.map((query, index) => query.error && <div key={projects[index].project_id}>
        <p className="font-semibold">{projects[index].project_name}</p>
        <ReadError error={query.error} />
        <button type="button" className="read-button" onClick={() => void query.refetch()}>Tải lại</button>
      </div>)}
      {queries.some((query) => query.isPending) && <LoadingSkeleton />}
      {rows.length > 0 && <ReadTable label="Yêu cầu được giao" resetKey={selected ?? ''}
        headings={['Phiên bản', 'Người gửi', 'Thiết bị', 'Thời gian chờ', 'Cảnh báo và vòng duyệt', 'Thao tác']}>
        {rows.map(({ request, project }) => <InboxRow key={request.id} request={request} project={projects.length > 1 ? project : undefined} now={now} />)}
      </ReadTable>}
      {rows.length === 0 && queries.every((query) => query.isSuccess) && <EmptyState>Chưa có yêu cầu chờ bạn duyệt.</EmptyState>}
    </section>
  </ReadPage>
}

function InboxRow({ request, project, now }: { request: ReleaseRequest; project?: string; now: number }) {
  const name = useProjectMembers(request.project_id)
  const comparison = useQuery({
    queryKey: ['comparison', request.id, request.revision, request.artifact_id, request.device_id],
    queryFn: ({ signal }) => extendedApi.comparison(request.id, signal),
  })
  const devices = useQuery({
    queryKey: ['devices', request.environment_id],
    queryFn: ({ signal }) => projectsApi.devices(request.environment_id, signal),
  })
  const control = useReleaseControl(request.project_id)
  const device = devices.data?.find(({ id }) => id === request.device_id)
  const artifact = comparison.data?.proposed
  const group = request.approval_group
  const required = group?.required_count ?? request.approver_ids?.length ?? 1
  const signed = group?.signed_count ?? request.signed_approver_ids?.length ?? 0
  const signedBy = group?.members.filter((item) => item.approval_id).map((item) => item.approver_id) ?? request.signed_approver_ids
  const warnings = comparison.data?.policy_warnings.filter((warning) => warning !== 'PERMISSIONS_ADDED') ?? []
  const quiet = comparison.isSuccess && required !== 2 && !signedBy?.length && !control.data?.frozen && !comparison.error && !warnings.length && !comparison.data?.permissions_added.length
  const minutes = Math.max(0, Math.floor((now / 1000 - request.updated_at) / 60))
  const waiting = minutes >= 1440 ? `${Math.floor(minutes / 1440)} ngày`
    : minutes >= 60 ? `${Math.floor(minutes / 60)} giờ ${minutes % 60} phút`
      : minutes ? `${minutes} phút` : 'Dưới 1 phút'
  return <tr>
    <td><p className="font-semibold">{artifact ? artifact.version_name || artifact.version_code : '—'}</p>
      {project && <p>{project}</p>}<p className="break-words text-sm text-muted-foreground">{request.reason}</p></td>
    <td>{name(request.requester_id)}</td>
    <td>{device?.name ?? request.device_id}{device && <p className="text-sm text-muted-foreground">{device.serial}</p>}</td>
    <td title={formatEpochSeconds(request.updated_at)}>{waiting}</td>
    <td className="space-y-1">
      {required === 2 && <p className="font-semibold">Đã ký {signed}/{required}</p>}
      {!!signedBy?.length && <p className="text-sm">{signedBy.map(name).join(', ')}</p>}
      {control.data?.frozen && <p className="text-warning">Dự án đang khóa phát hành</p>}
      {comparison.error ? <p className="text-warning">Chưa tải được cảnh báo APK</p>
        : warnings.map((warning) =>
          <p className="text-warning" key={warning}>{apkWarning(warning)}</p>)}
      {!!comparison.data?.permissions_added.length && <p className="text-warning">Thêm {comparison.data.permissions_added.length} quyền Android</p>}
      {quiet && <span className="text-text-muted">—</span>}
    </td>
    <td><Link to={`/requests/${request.id}`} className="read-button whitespace-nowrap">Xem yêu cầu</Link></td>
  </tr>
}
