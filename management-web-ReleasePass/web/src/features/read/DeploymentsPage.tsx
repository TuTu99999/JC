import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ListChecks, SearchCheck, Smartphone } from 'lucide-react'
import { canReadInvestigation } from '@/auth/permissions'
import { handoffApi } from '@/api/endpoints/handoff'
import { DeploymentActions } from '@/features/handoff/DeploymentActions'
import { pollAllowed } from '@/features/handoff/polling'
import { projectsApi } from '@/api/endpoints/phase-one'
import { readApi } from '@/api/endpoints/phase-two'
import { EmptyState, EpochTime, QueryView, ReadTable, StatusBadge } from '@/components/ReadUI'
import { PageHeader } from '@/components/ui/PageHeader'
import type { Device, Environment, Job, Me, Project } from '@/types/phase-one'
import { PAGE_SIZE } from '@/lib/pagination'
import { Pagination } from '@/components/ui/Pagination'

type DeploymentSelection = { initialEnvironment?: string; initialDevice?: string; initialApproval?: string; initialStatus?: string }

export function DeploymentsPage({ project, user, ...selection }: { project: Project | undefined; user?: Me } & DeploymentSelection) {
  if (!project) return <div className="space-y-6"><PageHeader title="Triển khai" />
    <section className="panel"><EmptyState>Chọn dự án để xem lượt triển khai.</EmptyState></section></div>
  const scope = <DeploymentScope key={`scope:${project.id}`} projectId={project.id} user={user} {...selection} />
  const list = <DeploymentList key={`list:${project.id}`} projectId={project.id} user={user} initialStatus={selection.initialStatus} />
  // Arriving from an approved request (approval in the link) means "prepare this one": put the device first.
  return <div className="space-y-6">
    <PageHeader title="Triển khai" />
    {selection.initialApproval ? <>{scope}{list}</> : <>{list}{scope}</>}
  </div>
}

function SectionTitle({ id, icon, title, children }: { id: string; icon: ReactNode; title: string; children?: ReactNode }) {
  return <div className="flex flex-wrap items-center justify-between gap-4">
    <div className="flex min-w-0 items-center gap-3">
      <span className="rounded-control bg-primary-soft p-2.5 text-primary-hover">{icon}</span>
      <h2 id={id} className="section-title min-w-0">{title}</h2>
    </div>
    {children && <div className="flex flex-wrap items-center gap-3">{children}</div>}
  </div>
}

function DeploymentList({ projectId, user, initialStatus = '' }: { projectId: string; user?: Me; initialStatus?: string }) {
  const [status, setStatus] = useState(initialStatus)
  const [mine, setMine] = useState(false)
  const [offset, setOffset] = useState(0)
  const investigate = !!user && canReadInvestigation(user, projectId)
  const query = useQuery({ queryKey: ['deployments', projectId, mine, offset, status, PAGE_SIZE],
    queryFn: ({ signal }) => handoffApi.deployments(projectId, mine, offset, signal, status),
    refetchInterval: ({ state }) => pollAllowed(state.error) ? 10000 : false,
    refetchIntervalInBackground: false })
  return <section className="panel space-y-5" aria-labelledby="deployment-list-title">
    <SectionTitle id="deployment-list-title" icon={<ListChecks size={22} aria-hidden="true" />} title="Tất cả lượt triển khai">
      <label className="w-full sm:w-56"><span className="sr-only">Trạng thái triển khai</span>
        <select aria-label="Trạng thái triển khai" className="read-select" value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0) }}>
          <option value="">Tất cả trạng thái</option>
          <option value="STARTED">Đang chạy</option>
          <option value="UNKNOWN">Chưa rõ kết quả</option>
          <option value="SUCCEEDED">Thành công</option>
          <option value="FAILED">Thất bại</option>
        </select>
      </label>
      <label className="flex min-h-11 items-center gap-2 whitespace-nowrap rounded-control border border-control-border px-4">
        <input type="checkbox" checked={mine} onChange={(event) => { setMine(event.target.checked); setOffset(0) }} /> Do tôi chuẩn bị</label>
    </SectionTitle>
    <QueryView query={query}>{(items) => <>
      {items.length ? <ReadTable pagination={false} label="Danh sách triển khai" headings={['Bản APK', 'Thiết bị', 'Người chuẩn bị', 'Chuẩn bị lúc', 'Trạng thái', ...(investigate ? ['Điều tra'] : [])]}>
        {items.slice(0, PAGE_SIZE).map((job) => <tr key={job.id}>
          <td><Link className="read-link font-semibold" to={`/deployments/${job.id}?project=${projectId}`}>
            {job.artifact.package_name} · {job.artifact.version_name}
          </Link></td>
          <td>{job.device_name}</td>
          <td>{job.prepared_by === user?.id ? 'Tôi' : job.prepared_by_username}</td>
          <td className="whitespace-nowrap"><EpochTime seconds={job.prepared_at} /></td>
          <td className="whitespace-nowrap"><StatusBadge status={job.status} /></td>
          {investigate && <td><Link className="read-link inline-flex items-center gap-1 whitespace-nowrap" to={`/deployments/${job.id}/investigation`}
            aria-label={`Điều tra sự cố ${job.artifact.version_name} lúc ${new Date(job.prepared_at * 1000).toLocaleString('vi-VN')}`}>
            <SearchCheck size={16} aria-hidden="true" />Điều tra</Link></td>}
        </tr>)}
      </ReadTable> : <EmptyState>Chưa có lượt triển khai trong danh sách này.</EmptyState>}
      <Pagination label="Trang triển khai" page={offset / PAGE_SIZE} hasNext={items.length > PAGE_SIZE}
        onPageChange={(page) => setOffset(page * PAGE_SIZE)} busy={query.isFetching} />
    </>}</QueryView>
  </section>
}

function DeploymentScope({ projectId, user, ...selection }: { projectId: string; user?: Me } & DeploymentSelection) {
  const environments = useQuery({
    queryKey: ['environments', projectId],
    queryFn: ({ signal }) => projectsApi.environments(projectId, signal),
  })
  return <section className="panel space-y-5">
    <SectionTitle id="deployment-scope-title" icon={<Smartphone size={22} aria-hidden="true" />} title="Triển khai theo thiết bị" />
    <QueryView query={environments}>{(items) => items.length === 0 ? <EmptyState>Dự án chưa có môi trường.</EmptyState>
      : <EnvironmentPicker items={items} projectId={projectId} user={user} {...selection} />}</QueryView>
  </section>
}

function EnvironmentPicker({ items, projectId, user, initialEnvironment, initialDevice, initialApproval }: {
  items: Environment[]; projectId: string; user?: Me
} & DeploymentSelection) {
  const [selected, select] = useState(initialEnvironment)
  const environment = items.find((item) => item.id === selected) ?? items[0]
  const devices = useQuery({
    queryKey: ['devices', environment.id],
    queryFn: ({ signal }) => projectsApi.devices(environment.id, signal),
  })
  const field = <label className="block space-y-1.5 text-sm font-medium">
    <span>Môi trường</span>
    <select className="read-select" value={environment.id} onChange={(event) => select(event.target.value)}>
      {items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
    </select>
  </label>
  return <QueryView query={devices}>{(items) => items.length === 0
    ? <><div className="grid gap-4 md:grid-cols-2">{field}</div><EmptyState>Môi trường chưa có thiết bị.</EmptyState></>
    : <DevicePicker key={environment.id} items={items} projectId={projectId} user={user} environmentField={field}
      initialDevice={environment.id === initialEnvironment ? initialDevice : undefined} initialApproval={initialApproval} />}</QueryView>
}

function DevicePicker({ items, projectId, user, initialDevice, initialApproval, environmentField }: {
  items: Device[]; projectId: string; user?: Me; environmentField: ReactNode
} & DeploymentSelection) {
  const [selected, select] = useState(initialDevice)
  const device = items.find((item) => item.id === selected) ?? items[0]
  const deployments = useQuery({
    queryKey: ['device-deployments', device.id],
    queryFn: ({ signal }) => projectsApi.deployments(device.id, signal),
    refetchInterval: ({ state }) => pollAllowed(state.error) ? 10000 : false,
    refetchOnWindowFocus: ({ state }) => pollAllowed(state.error),
    refetchOnReconnect: ({ state }) => pollAllowed(state.error),
    refetchIntervalInBackground: false,
  })
  return <>
    <div className="grid gap-4 md:grid-cols-2">
      {environmentField}
      <label className="block space-y-1.5 text-sm font-medium">
        <span>Thiết bị</span>
        <select className="read-select" value={device.id} onChange={(event) => select(event.target.value)}>
          {items.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.serial}</option>)}
        </select>
      </label>
    </div>
    <QueryView query={deployments}>{({ jobs, current_deployment_id: current }) => {
      const currentJob = jobs.find((job) => job.id === current)
      return <>
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
          <span className="text-text-secondary">Bản đang cài</span>
          {current ? <Link className="read-link font-semibold" to={`/deployments/${current}?project=${projectId}`}>
            {currentJob ? <CurrentVersion job={currentJob} /> : 'Xem lượt hiện hành'}</Link>
            : <span className="font-semibold">Chưa có bản nào được cài.</span>}
          {!device.runner_id && <span className="text-warning">· Chưa gán runner</span>}
        </p>
        {user && <DeploymentActions key={device.id} user={user} projectId={projectId} device={device} jobs={jobs}
          initialApproval={device.id === initialDevice ? initialApproval : undefined} />}
      </>
    }}</QueryView>
  </>
}

// Device jobs carry no APK label; the request and artifact are usually cached already.
function CurrentVersion({ job }: { job: Job }) {
  const request = useQuery({ queryKey: ['release-request', job.request_id], queryFn: ({ signal }) => projectsApi.request(job.request_id, signal) })
  const artifactId = request.data?.artifact_id
  const artifact = useQuery({ queryKey: ['artifact', artifactId], enabled: !!artifactId, queryFn: ({ signal }) => readApi.artifact(artifactId!, signal) })
  const name = artifact.data?.version_name
  return name ? `${name} (${artifact.data?.version_code})` : job.observed_version_code ? `Version code ${job.observed_version_code}` : 'Xem lượt hiện hành'
}
