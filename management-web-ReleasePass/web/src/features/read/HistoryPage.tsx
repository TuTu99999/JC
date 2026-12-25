import { PaginatedItems } from '@/components/ui/Pagination'
import { useQueries, useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { projectsApi } from '@/api/endpoints/phase-one'
import { readApi } from '@/api/endpoints/phase-two'
import { canCreateRollback, canExportHistory, hasProjectRole } from '@/auth/permissions'
import { DownloadButton } from '@/components/DownloadButton'
import { EmptyState, EpochTime, HashText, QueryView, ReadPage, StatusBadge } from '@/components/ReadUI'
import { RollbackPicker } from '@/features/developer/RollbackPicker'
import type { Me } from '@/types/phase-one'
import type { History } from '@/types/phase-two'
import { actionLabels } from './request-labels'
import { useProjectMembers } from './useProjectMembers'

export function HistoryPage({ projectId, projectName = projectId, user }: { projectId: string; projectName?: string; user?: Me }) {
  const history = useQuery({
    queryKey: ['project-history', projectId],
    queryFn: ({ signal }) => readApi.history(projectId, signal),
  })
  return <ReadPage title="Lịch sử và rollback">
    <QueryView query={history}>{(items) => <>
      {user && hasProjectRole(user, projectId, 'DEVELOPER') && canCreateRollback(user, projectId) &&
        <RollbackPicker projectId={projectId} projectName={projectName} user={user} jobs={items.deployments} requests={items.requests} />}
      <HistoryContent key={projectId} projectId={projectId} history={items} download={user && canExportHistory(user, projectId) &&
        <DownloadButton fetchFile={() => readApi.downloadHistory(projectId)} filename={`releasepass-${projectId}.csv`} label="Tải CSV" />
      } />
    </>}</QueryView>
  </ReadPage>
}

function HistoryContent({ projectId, history, download }: { projectId: string; history: History; download?: ReactNode }) {
  const name = useProjectMembers(projectId)
  const [device, setDevice] = useState('')
  const [action, setAction] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const environments = [...new Set(history.requests.map((item) => item.environment_id))]
  const deviceQueries = useQueries({ queries: environments.map((id) => ({
    queryKey: ['devices', id], queryFn: ({ signal }: { signal: AbortSignal }) => projectsApi.devices(id, signal),
  })) })
  const deviceNames = new Map(deviceQueries.flatMap(({ data }) => (data ?? []).map((item) => [item.id, item.name] as const)))
  const devices = [...new Set([...history.requests, ...history.deployments].map((item) => item.device_id))]
  const start = from ? Date.parse(from + 'T00:00:00+07:00') / 1000 : -Infinity
  const end = to ? Date.parse(to + 'T00:00:00+07:00') / 1000 + 86400 : Infinity
  const rows = history.requests.filter((item) => !action || item.action === action)
    .map((request) => {
      const approvals = history.approvals.filter((item) => item.request_id === request.id)
      const requestMatches = !device || request.device_id === device
      const events = [
        ...(requestMatches ? [
          { id: request.id, at: request.created_at, content: <>Tạo yêu cầu</> },
          ...(request.updated_at > request.created_at
            ? [{ id: request.id + '-updated', at: request.updated_at, content: <>Cập nhật yêu cầu</> }] : []),
          ...approvals.map((item) => ({ id: item.id, at: item.issued_at,
            content: <>Cấp lượt duyệt · {name(item.approver_id)} <StatusBadge status={item.status} /></> })),
          ...history.revocations.filter((item) => approvals.some((approval) => approval.id === item.approval_id))
            .map((item) => ({ id: item.id, at: item.created_at, content: <>Thu hồi lượt duyệt · {name(item.actor_id)} · <span>{item.reason}</span></> })),
        ] : []),
        ...history.deployments.filter((item) => item.request_id === request.id && (!device || item.device_id === device)).flatMap((item) => [
          { id: item.id, at: item.prepared_at, content: <>
            <Link className="read-link" to={`/deployments/${item.id}?project=${projectId}`}>Chuẩn bị triển khai</Link>
            {item.device_id !== request.device_id && <span> · {deviceNames.get(item.device_id) ?? item.device_id}</span>}
            {item.finished_at === null && <StatusBadge status={item.status} />}
          </> },
          ...(item.started_at === null ? [] : [{ id: item.id + '-started', at: item.started_at, content: <>Bắt đầu triển khai</> }]),
          ...(item.finished_at === null ? [] : [{ id: item.id + '-finished', at: item.finished_at, content: <>
            Kết thúc triển khai <StatusBadge status={item.status} />
            {item.status === 'SUCCEEDED' && <HashText hash={item.installed_sha256} label="SHA-256 đã cài" />}
          </> }]),
        ]),
      ].filter(({ at }) => at >= start && at < end).sort((a, b) => a.at - b.at)
      return { request, events }
    }).filter(({ events }) => events.length)

  return <section className="panel space-y-4" aria-labelledby="project-timeline">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 id="project-timeline" className="section-title">Dòng thời gian phát hành</h2>
      {download}
    </div>
    <div className="flex flex-wrap gap-3">
      <label className="grid gap-1">Thiết bị
        <select className="read-select" value={device} onChange={(event) => setDevice(event.target.value)}>
          <option value="">Tất cả</option>
          {devices.map((id) => <option key={id} value={id}>{deviceNames.get(id) ?? id}</option>)}
        </select>
      </label>
      <label className="grid gap-1">Hành động
        <select className="read-select" value={action} onChange={(event) => setAction(event.target.value)}>
          <option value="">Tất cả</option>
          {Object.entries(actionLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
      <label className="grid gap-1">Từ ngày
        <input className="read-select" type="date" value={from} max={to || undefined} onChange={(event) => setFrom(event.target.value)} />
      </label>
      <label className="grid gap-1">Đến ngày
        <input className="read-select" type="date" value={to} min={from || undefined} onChange={(event) => setTo(event.target.value)} />
      </label>
    </div>
    {rows.length === 0 && <EmptyState>{history.requests.length ? 'Không có sự kiện khớp bộ lọc.' : 'Chưa có yêu cầu trong lịch sử.'}</EmptyState>}
    <PaginatedItems label="lịch sử phát hành" resetKey={[device, action, from, to].join('|')}>{rows.map(({ request, events }) => <article key={request.id} className="space-y-2 border-t border-border pt-3">
      <h3 className="font-semibold"><Link className="read-link" to={`/requests/${request.id}`}>{request.reason || request.release_id}</Link></h3>
      <p className="break-all text-sm">{actionLabels[request.action]} · {deviceNames.get(request.device_id) ?? request.device_id} <StatusBadge status={request.status} /></p>
      <PaginatedItems label={`sự kiện ${request.id}`} as="ol" className="space-y-2 border-s border-border ps-4">
        {events.map(({ id, at, content }) => <li key={id} className="flex flex-wrap justify-between gap-2">
          <div>{content}</div><span className="text-sm text-muted-foreground"><EpochTime seconds={at} /></span>
        </li>)}
      </PaginatedItems>
    </article>)}</PaginatedItems>
  </section>
}
