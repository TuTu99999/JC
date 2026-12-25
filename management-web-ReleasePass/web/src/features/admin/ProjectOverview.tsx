import { useQueries, useQuery } from '@tanstack/react-query'
import { CalendarDays, Clock3, Folder, Package, Smartphone, Users, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ApiError } from '@/api/client'
import { adminApi } from '@/api/endpoints/admin'
import { projectsApi } from '@/api/endpoints/phase-one'
import { readApi } from '@/api/endpoints/phase-two'
import { EpochTime, StatusBadge } from '@/components/ReadUI'
import { ErrorBanner } from '@/components/ErrorBanner'
import type { Project } from '@/types/phase-one'
import { currentJob, overviewHistory } from './project-overview'

export function ProjectOverview({ project }: { project: Project }) {
  const members = useQuery({ queryKey: ['project-members', project.id], queryFn: ({ signal }) => readApi.members(project.id, signal) })
  const history = useQuery({ queryKey: ['project-history', project.id], queryFn: ({ signal }) => readApi.history(project.id, signal), refetchOnWindowFocus: true })
  const policy = useQuery({ queryKey: ['apk-policy', project.id], queryFn: ({ signal }) => adminApi.policy(project.id, signal) })
  const environments = useQuery({ queryKey: ['environments', project.id], queryFn: ({ signal }) => projectsApi.environments(project.id, signal) })
  const deviceQueries = useQueries({ queries: (environments.data ?? []).map((environment) => ({
    queryKey: ['devices', environment.id], queryFn: ({ signal }: { signal: AbortSignal }) => projectsApi.devices(environment.id, signal),
  })) })
  const devices = [...new Map(deviceQueries.flatMap((query) => query.data ?? []).map((device) => [device.id, device])).values()]
  const states = useQueries({ queries: devices.map((device) => ({ queryKey: ['device-deployments', device.id],
    queryFn: ({ signal }: { signal: AbortSignal }) => projectsApi.deployments(device.id, signal), staleTime: 0, refetchOnWindowFocus: true,
  })) })
  const deviceError = environments.isError || deviceQueries.some((query) => query.isError)
  const devicePending = environments.isPending || deviceQueries.some((query) => query.isPending)
  const installed = currentJob(states[0]?.data)
  const model = overviewHistory(history.data, project.id, members.data)
  const latestArtifactId = model.latest && model.requests.get(model.latest.request_id)?.artifact_id
  const installedArtifactId = devices.length === 1 && installed ? model.requests.get(installed.request_id)?.artifact_id : undefined
  const latestArtifact = useQuery({ queryKey: ['artifact', latestArtifactId], enabled: !!latestArtifactId,
    queryFn: ({ signal }) => readApi.artifact(latestArtifactId!, signal) })
  const installedArtifact = useQuery({ queryKey: ['artifact', installedArtifactId], enabled: !!installedArtifactId,
    queryFn: ({ signal }) => readApi.artifact(installedArtifactId!, signal) })
  const installedError = deviceError || states.some((query) => query.isError)
  const installedPending = devicePending || states.some((query) => query.isPending)
  const policyMissing = policy.error instanceof ApiError && policy.error.status === 404
  const issues = [...new Set([members.error, history.error, environments.error, ...deviceQueries.map((query) => query.error),
    ...states.map((query) => query.error), latestArtifact.error, installedArtifact.error, policyMissing ? null : policy.error].filter((error) => error !== null))]
  const latestDevice = devices.find((device) => device.id === model.latest?.device_id)
  const count = members.data ? new Set(members.data.map((item) => item.id)).size : undefined
  const developers = members.data?.filter((item) => item.roles.includes('DEVELOPER')).length ?? 0
  const approvers = members.data?.filter((item) => item.roles.includes('APPROVER')).length ?? 0
  let installedValue: ReactNode = '—'
  let installedDetail: ReactNode = installedError ? 'Chưa tải được' : installedPending ? 'Đang tải…' : !devices.length ? 'Chưa có thiết bị' : 'Chưa triển khai'
  if (!installedError && !installedPending && devices.length > 1) {
    installedValue = `${states.filter((query) => currentJob(query.data)).length}/${devices.length}`
    installedDetail = 'thiết bị có bản cài'
  } else if (!installedError && !installedPending && installed) {
    installedValue = installedArtifact.data?.version_name ?? '—'
    installedDetail = installedArtifact.error || history.isError ? 'Chưa đọc được phiên bản'
      : installedArtifact.data ? <StatusBadge status="SUCCEEDED" /> : history.isSuccess && !installedArtifactId ? 'Chưa tìm thấy thông tin bản cài' : 'Đang đọc phiên bản…'
  }
  return <div className="space-y-5">
    <div className="grid gap-4 sm:grid-cols-3">
      <Metric title="Thành viên" icon={Users} color="bg-teal-50 text-teal-700" value={members.isError ? '—' : count ?? '—'}
        detail={members.isError ? 'Chưa tải được' : members.isPending ? 'Đang tải…' : `${developers} Developer · ${approvers} Approver`} />
      <Metric title="Bản đang cài" icon={Package} color="bg-emerald-50 text-emerald-700" value={installedValue} detail={installedDetail} />
      <Metric title="Chờ duyệt" icon={Clock3} color="bg-amber-50 text-amber-700" value={history.data && !history.isError ? model.pending : '—'}
        detail={history.isError ? 'Chưa tải được' : history.isPending ? 'Đang tải…' : model.pending > 0 ? <span className="inline-block size-2 rounded-full bg-amber-500" aria-label="Có yêu cầu chờ duyệt" /> : 'Không có yêu cầu chờ'} />
    </div>
    {issues.map((error, index) => <ErrorBanner key={index} error={error} />)}
    <div className="grid items-start gap-5 xl:grid-cols-[1.3fr_1fr]">
      <section className="panel space-y-4" aria-label="Thông tin dự án">
        <SectionTitle icon={Folder}>Thông tin dự án</SectionTitle>
        <dl className="divide-y divide-border text-sm">
          <Info label="Tên dự án">{project.name}</Info>
          <Info label="Package">{policyMissing ? 'Chưa cấu hình' : policy.isError ? 'Chưa tải được' : policy.data?.package_name ?? 'Đang tải…'}</Info>
          <Info label="Môi trường">{environments.isError ? 'Chưa tải được' : environments.isPending ? 'Đang tải…' : describe(environments.data ?? [], 'môi trường')}</Info>
          <Info label="Thiết bị">{deviceError ? 'Chưa tải được' : devicePending ? 'Đang tải…' : describe(devices, 'thiết bị')}</Info>
        </dl>
      </section>
      <section className="panel space-y-4" aria-label="Bản phát hành gần nhất">
        <SectionTitle icon={Package}>Bản phát hành gần nhất</SectionTitle>
        {history.isError ? <Muted>Chưa tải được bản phát hành.</Muted> : history.isPending ? <Muted>Đang tải…</Muted> : !model.latest ? <Muted>Chưa có lượt triển khai.</Muted> : <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="min-w-0 break-words font-semibold">{model.requests.get(model.latest.request_id)?.action === 'ROLLBACK' ? 'Rollback' : project.name}{latestArtifact.data ? ` · ${latestArtifact.data.version_name}` : ''}</p>
            <StatusBadge status={model.latest.status} />
          </div>
          <div className="space-y-2 text-sm text-text-secondary">
            <p className="flex items-center gap-2"><Smartphone size={17} aria-hidden="true" /><span className="min-w-0 break-words">{latestDevice?.name ?? (devicePending ? 'Đang đọc thiết bị…' : 'Chưa xác định thiết bị')}</span></p>
            <p className="flex items-center gap-2"><CalendarDays size={17} aria-hidden="true" /><EpochTime seconds={model.latest.finished_at ?? model.latest.started_at ?? model.latest.prepared_at} /></p>
          </div>
          <div className="flex justify-end border-t border-border pt-2"><Link className="read-link" to={`/deployments/${model.latest.id}?project=${project.id}`}>Xem triển khai</Link></div>
        </>}
      </section>
    </div>
    <section className="panel space-y-4" aria-label="Hoạt động gần đây của dự án">
      <SectionTitle icon={Clock3}>Hoạt động gần đây</SectionTitle>
      {history.isError ? <Muted>Chưa tải được hoạt động.</Muted> : history.isPending ? <Muted>Đang tải…</Muted> : model.events.length === 0 ? <Muted>Chưa có hoạt động.</Muted>
        : <ol className="ml-2 border-l border-border">{model.events.map((event) => <li key={event.id} className="relative ml-4 flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
          <span aria-hidden="true" className="absolute -left-[21px] size-2 rounded-full bg-teal-400" />
          <span className="min-w-0 break-words font-medium">{event.text}</span><span className="text-xs text-text-secondary"><EpochTime seconds={event.at} /></span>
        </li>)}</ol>}
    </section>
  </div>
}

function Metric({ title, icon: Icon, color, value, detail }: { title: string; icon: LucideIcon; color: string; value: ReactNode; detail: ReactNode }) {
  return <article className="panel flex min-w-0 items-start gap-3" aria-label={title}>
    <span className={`flex size-11 shrink-0 items-center justify-center rounded-control ${color}`}><Icon size={23} aria-hidden="true" /></span>
    <div className="min-w-0 space-y-1"><h2 className="text-sm font-semibold">{title}</h2><p className="break-words text-3xl font-bold tabular-nums">{value}</p><div className="text-xs text-text-secondary">{detail}</div></div>
  </article>
}
function SectionTitle({ icon: Icon, children }: { icon: LucideIcon; children: ReactNode }) {
  return <h2 className="section-title flex items-center gap-3 border-b border-border pb-3"><Icon size={21} aria-hidden="true" className="shrink-0 text-primary" />{children}</h2>
}
function Info({ label, children }: { label: string; children: ReactNode }) {
  return <div className="grid gap-1 py-3 sm:grid-cols-[8rem_minmax(0,1fr)] sm:gap-4"><dt className="text-text-secondary">{label}</dt><dd className="min-w-0 break-words font-medium">{children}</dd></div>
}
function Muted({ children }: { children: ReactNode }) { return <p className="text-sm text-text-secondary">{children}</p> }
function describe(items: { name: string }[], noun: string) { return items.length === 0 ? 'Chưa cấu hình' : items.length === 1 ? items[0].name : `${items.length} ${noun}` }
